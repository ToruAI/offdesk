"""Thread-affine, expiring read snapshots for MCP continuations."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, ExitStack
from functools import partial
import asyncio
import math
import time
from typing import Any
from uuid import UUID, uuid4

import anyio
from mcp.server.fastmcp.utilities.func_metadata import func_metadata
from mcp.types import CallToolResult

from .. import search, workspace
from ..ontology.context import AgentContext


READ_MAX_BYTES = 65536
SNAPSHOT_LIMIT = 16
SNAPSHOT_TTL = 120
JSON_RPC_HEADROOM = 1024


def _read_result() -> dict[str, Any]:
    """Declare the same output shape as the public read tools."""
    return {}


_READ_METADATA = func_metadata(_read_result)


def response_size(result):
    """Measure the SDK's text AND structured payload, plus JSON-RPC framing."""
    content, structured = _READ_METADATA.convert_result(result)
    payload = CallToolResult(content=content, structuredContent=structured)
    return len(payload.model_dump_json(by_alias=True, exclude_none=True).encode('utf-8')) + JSON_RPC_HEADROOM


class ReadSessions:
    def __init__(self, client, *, max_bytes=READ_MAX_BYTES, capacity=SNAPSHOT_LIMIT,
                 ttl=SNAPSHOT_TTL, clock=time.monotonic):
        if (isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1
                or isinstance(ttl, bool) or not isinstance(ttl, (int, float))
                or not math.isfinite(ttl) or ttl <= 0):
            raise ValueError('Read snapshot capacity must be positive and TTL must be finite and positive')
        self.client = client
        self.max_bytes = max_bytes
        self.capacity = capacity
        self.ttl = ttl
        self.clock = clock
        self._snapshots = {}
        self._executor = None
        # Runs on the single read thread, so the loaded model is never shared across threads.
        self._semantic = search.searcher(client)

    @asynccontextmanager
    async def lifespan(self):
        if self._executor is not None:
            raise RuntimeError('Read snapshot lifecycle is already running')
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='fde-read')
        try:
            async with anyio.create_task_group() as tasks:
                tasks.start_soon(self._expire_idle)
                try:
                    yield self
                finally:
                    tasks.cancel_scope.cancel()
        finally:
            with anyio.CancelScope(shield=True):
                try:
                    await self._run(self._close_all)
                finally:
                    self._executor.shutdown(wait=True)
                    self._executor = None

    async def active_count(self):
        """Report live snapshots without refreshing or expiring their deadlines."""
        return await self._run(len, self._snapshots)

    async def read(self, method, **arguments):
        if method not in {'get_context', 'get_sources', 'search_nodes'}:
            raise ValueError('Unknown read method')
        return await self._run(self._read, method, arguments)

    async def _run(self, function, *arguments):
        if self._executor is None:
            raise RuntimeError('Read snapshot lifecycle is not running')
        with anyio.CancelScope(shield=True):
            return await asyncio.get_running_loop().run_in_executor(
                self._executor, partial(function, *arguments))

    async def _expire_idle(self):
        while True:
            await anyio.sleep(min(self.ttl / 2, 5))
            await self._run(self._expire)

    def _read(self, method, arguments):
        self._expire()
        cursor = arguments.get('cursor')
        if cursor is not None:
            if not isinstance(cursor, str):
                raise ValueError('Invalid cursor')
            prefix, separator, token = cursor.partition('.')
            try:
                if not separator or str(UUID(prefix)) != prefix or str(UUID(token)) != token:
                    raise ValueError
            except ValueError:
                raise ValueError('Invalid cursor') from None
            if prefix not in self._snapshots:
                raise ValueError('Unknown or expired cursor for this workspace')
            stack, reader, _ = self._snapshots[prefix]
            try:
                result = getattr(reader, method)(**arguments)
            except ValueError:
                # Invalid selectors/tokens and packing failures must not consume valid continuations.
                raise
            except Exception:
                self._close(prefix)
                raise
        else:
            if len(self._snapshots) >= self.capacity:
                raise ValueError('Read snapshot capacity reached; finish existing cursors or wait for expiry')
            prefix = str(uuid4())
            stack = ExitStack()
            try:
                graph = stack.enter_context(workspace.open_graph(self.client))
                reader = AgentContext(graph, max_bytes=self.max_bytes,
                                      cursor_prefix=prefix + '.', response_size=response_size,
                                      semantic=self._semantic)
                result = getattr(reader, method)(**arguments)
            except BaseException:
                stack.close()
                raise
        if reader.has_pending:
            self._snapshots[prefix] = (stack, reader, self.clock() + self.ttl)
        else:
            self._snapshots.pop(prefix, None)
            stack.close()
        return result

    def _expire(self):
        now = self.clock()
        for prefix, (_, _, deadline) in list(self._snapshots.items()):
            if deadline <= now:
                self._close(prefix)

    def _close(self, prefix):
        stack, _, _ = self._snapshots.pop(prefix)
        stack.close()

    def _close_all(self):
        errors = []
        for prefix in list(self._snapshots):
            try:
                self._close(prefix)
            except Exception as error:
                errors.append(error)
        if errors:
            raise ExceptionGroup('Failed to close read snapshots', errors)
