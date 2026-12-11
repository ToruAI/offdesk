"""MCP protocol checks against temporary real Relate stores (no graph/SDK mocks)."""
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
import asyncio
import tempfile
import unittest
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import JSONRPCResponse

from tools import workspace
from tools.mcp.server import create_server
from tools.mcp.reads import JSON_RPC_HEADROOM, READ_MAX_BYTES, ReadSessions, response_size
from tools.ontology.enums import TYPES
from tools.ontology.context import AgentContext
from tools.ontology.graph import Graph


FRAMEWORK = Path(__file__).resolve().parents[1]
TOOLS = {'get_schema', 'find_nodes', 'get_context', 'get_sources', 'inspect', 'get_sc_ontology',
         'add_node', 'add_value', 'link_node', 'update_node'}
BODY = 'Acme employs Ada. Delays cost 10 to 20 PLN. Ada owns Delays. Another quote.'


class McpTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.client = Path(self.temp.name) / 'client'
        self.client.mkdir()
        self.server = create_server(self.client)

    @asynccontextmanager
    async def session(self, server=None):
        async with create_connected_server_and_client_session(
                server or self.server, read_timeout_seconds=timedelta(seconds=30)) as session:
            yield session

    async def call(self, session, tool, **arguments):
        result = await session.call_tool(tool, arguments)
        self.assertFalse(result.isError, result.content)
        self.assertIsInstance(result.structuredContent, dict)
        if tool in {'get_context', 'get_sources', 'find_nodes'}:
            measured = len(result.model_dump_json(by_alias=True, exclude_none=True).encode('utf-8'))
            self.assertEqual(response_size(result.structuredContent), measured + JSON_RPC_HEADROOM)
            wire = JSONRPCResponse(jsonrpc='2.0', id=1,
                                   result=result.model_dump(by_alias=True, exclude_none=True))
            self.assertLessEqual(len(wire.model_dump_json(by_alias=True, exclude_none=True).encode('utf-8')),
                                 READ_MAX_BYTES)
        return result.structuredContent

    async def error(self, session, tool, text, **arguments):
        result = await session.call_tool(tool, arguments)
        self.assertTrue(result.isError, result)
        self.assertIn(text.lower(), ' '.join(getattr(item, 'text', '') for item in result.content).lower())

    async def source(self, session):
        result = await self.call(session, 'add_node', name='Notes', type='source', meta={
            'kind': 'document', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Client ledger',
        })
        self.assertNotIn('body', result['node']['properties'])
        return result['node']['id']

    async def entity(self, session, source, name='Delays', kind='problem', **meta):
        return (await self.call(session, 'add_node', name=name, type=kind,
                                meta=meta, source=source, quote=name))['node']['id']

    async def value(self, session, source, problem):
        return (await self.call(session, 'add_value', problem=problem, kind='annual_loss',
                                meta={'low': 10, 'high': 20, 'unit': 'PLN/year',
                                      'basis': 'document', 'author': 'agent'},
                                source=source, quote='10 to 20 PLN'))['node']['id']

    async def test_schema_and_absent_workspace_reads(self):
        async with self.session() as session:
            listed = (await session.list_tools()).tools
            self.assertEqual({tool.name for tool in listed}, TOOLS)
            for tool in listed:
                self.assertTrue(tool.description)
                self.assertEqual(tool.inputSchema['type'], 'object')
                self.assertIsNotNone(tool.outputSchema)
                self.assertNotIn('client', tool.inputSchema.get('properties', {}))
            schema = await self.call(session, 'get_schema')
            self.assertIn('consent', schema['metadata']['source'])
            self.assertIn('SOURCED_FROM', schema['relations'])
            self.assertIn('verification', schema['review']['values'])
            self.assertIn('not a privacy', schema['privacy'])
            self.assertEqual(await self.call(session, 'find_nodes'), {'nodes': [], 'next_offset': None})
            overview = await self.call(session, 'get_context')
            self.assertEqual(overview['nodes'], [])
            self.assertEqual(overview['relationships'], [])
            self.assertEqual(overview['sources'], [])
            self.assertIsNone(overview['next_cursor'])
            await self.error(session, 'get_context', 'UUID', nodes=['Acme'])
            await self.error(session, 'get_context', 'nodes', nodes=[])
            await self.error(session, 'get_context', 'query', query='')
            await self.error(session, 'get_context', 'mutually exclusive', query='Acme', nodes=[str(uuid4())])
            await self.error(session, 'find_nodes', 'limit', limit=True)
            await self.error(session, 'get_sources', 'nodes', nodes=[True])
            await self.error(session, 'get_sources', 'nodes')
            self.assertEqual((await self.call(session, 'inspect', section='stage'))['stage'], 'start')
            await self.error(session, 'inspect', 'section', section='integrity')
            self.assertIn('No company node yet: start with guidelines/start.md.',
                          (await self.call(session, 'inspect', section='gaps'))['gaps'])
            await self.call(session, 'inspect', section='poc')
            await self.error(session, 'inspect', 'section', section='unknown')
        self.assertFalse(workspace.exists(self.client))

    async def test_creation_evidence_reads_and_fresh_connections(self):
        async with self.session() as session:
            await self.error(session, 'add_node', 'consent', name='Interview', type='source', meta={
                'kind': 'interview', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Visit',
            })
            source = await self.source(session)
            await self.error(session, 'add_node', 'source and quote', name='Acme', type='Entity', meta={'category': 'company'})
            await self.error(session, 'add_node', 'quote found', name='Acme', type='Entity',
                             meta={'category': 'company'}, source=source, quote='Invented evidence')
            company = await self.entity(session, source, 'Acme', 'Entity', category='company', aliases=['ALTERNATE'])
            other = await self.entity(session, source, 'Another quote', 'Entity', category='company')
            self.assertNotEqual(company, other)
            found = await self.call(session, 'find_nodes', name='alternate', type='Entity')
            self.assertEqual([node['id'] for node in found['nodes']], [company])
            page = await self.call(session, 'find_nodes', type='Entity', limit=1)
            next_page = await self.call(session, 'find_nodes', type='Entity', limit=1, offset=page['next_offset'])
            self.assertEqual({page['nodes'][0]['id'], next_page['nodes'][0]['id']}, {company, other})
            self.assertIsNone(next_page['next_offset'])
            source_page = await self.call(session, 'get_sources', nodes=[source])
            self.assertEqual(source_page['sources'][0]['body'], BODY)
            self.assertNotIn('body', source_page['sources'][0]['properties'])
            self.assertIsNone(source_page['next_cursor'])
            await self.error(session, 'get_sources', 'source', nodes=[company])
            await self.error(session, 'get_context', 'UUID', nodes=['Acme'])
            problem = await self.entity(session, source)
            value = await self.value(session, source, problem)
            await self.error(session, 'add_value', 'already has', problem=problem, kind='annual_loss',
                             meta={'low': 1, 'high': 2, 'unit': 'PLN', 'author': 'agent', 'basis': 'estimate'},
                             source=source, quote='10 to 20 PLN')
            person = await self.entity(session, source, 'Ada', 'Entity', category='person')
            await self.call(session, 'link_node', source=person, target=problem, relation='OWNS',
                            source_id=source, quote='Ada owns Delays', first_hand=True)
            await self.error(session, 'link_node', 'Invalid endpoints', source=problem, target=company,
                             relation='OWNS', source_id=source, quote='Acme')
            await self.error(session, 'link_node', 'quote found', source=person, target=problem,
                             relation='OWNS', source_id=source, quote='Unstated ownership')
            detail = await self.call(session, 'get_context', nodes=[problem])
            self.assertIn(problem, {node['id'] for node in detail['nodes']})
            self.assertTrue(any(edge['type'] == 'OWNS' and edge['source'] == person
                                and edge['target'] == problem and edge['properties']['first_hand']
                                for edge in detail['relationships']))
            self.assertTrue(any(edge['type'] == 'HAS_VALUE' and edge['target'] == value
                                for edge in detail['relationships']))
            citation = next(edge for edge in detail['relationships']
                            if edge['type'] == 'SOURCED_FROM' and edge['source'] == problem)
            self.assertEqual(citation['properties']['quote'], 'Delays')
            self.assertEqual(citation['target'], source)
            self.assertEqual(detail['sources'][0]['body'], BODY)
            self.assertEqual((await self.call(session, 'inspect', section='stage'))['company'], 'Acme')
            self.assertTrue((await self.call(session, 'inspect', section='gaps'))['gaps'])
            self.assertEqual((await self.call(session, 'inspect', section='poc'))['poc'][0]['id'], problem)
            # An external writer can acquire the store after each completed MCP call.
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(company, {'name': 'Renamed'})
            self.assertEqual((await self.call(session, 'get_context', nodes=[company]))['nodes'][0]['name'], 'Renamed')
            await self.call(session, 'update_node', node=company, changes={'name': 'Again'})
            with workspace.open_graph(self.client) as graph:
                self.assertEqual(graph.read_nodes([company])[0]['name'], 'Again')

    async def test_review_and_verification_boundaries(self):
        async with self.session() as session:
            source = await self.source(session)
            problem = await self.entity(session, source)
            value = await self.value(session, source, problem)
            for changes in ({'review': 'approved'}, {'review': 'proposed'}, {'review': None},
                            {'verdict': 'confirmed'}, {'verified_by': 'FDE'},
                            {'verification_source': source}, {'verification_quote': '10 to 20 PLN'}):
                await self.error(session, 'update_node', 'Agents cannot', node=value, changes=changes)
            await self.error(session, 'add_node', 'Agents cannot', name='Acme', type='Entity',
                             meta={'review': 'approved'}, source=source, quote='Acme')
            await self.error(session, 'add_value', 'Agents cannot', problem=problem, kind='frequency',
                             meta={'low': 1, 'high': 2, 'unit': 'year', 'basis': 'data',
                                   'author': 'agent', 'verified_by': 'FDE'}, source=source, quote='Acme')
            await self.error(session, 'update_node', 'immutable', node=source, changes={'body': 'Changed'})
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(value, {'verdict': 'confirmed', 'verified_by': 'FDE',
                                         'verification_source': source, 'verification_quote': '10 to 20 PLN',
                                         'review': 'approved'})
            unchanged = await self.call(session, 'update_node', node=value, changes={'low': 10})
            self.assertEqual(unchanged['node']['properties']['verdict'], 'confirmed')
            self.assertEqual(unchanged['node']['properties']['review'], 'approved')
            await self.error(session, 'link_node', 'reopen', source=value, target=source,
                             relation='SOURCED_FROM', quote='Another quote')
            edited = await self.call(session, 'update_node', node=value, changes={'high': 21})
            props = edited['node']['properties']
            self.assertEqual(props['verdict'], 'unverified')
            self.assertEqual(props['review'], 'proposed')
            for field in ('verified_by', 'verification_source', 'verification_quote'):
                self.assertNotIn(field, props)
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(problem, {'review': 'rejected'})
            await self.error(session, 'link_node', 'reopen', source=problem, target=source,
                             relation='SOURCED_FROM', quote='Another quote')
            reopened = await self.call(session, 'update_node', node=problem, changes={'description': 'New information'})
            self.assertEqual(reopened['node']['properties']['review'], 'proposed')
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(problem, {'review': 'approved'})
            await self.error(session, 'add_value', 'reopen', problem=problem, kind='frequency',
                             meta={'low': 1, 'high': 2, 'unit': 'year', 'basis': 'estimate', 'author': 'agent'},
                             source=source, quote='Acme')

    async def test_reviewed_relationship_cannot_be_mutated(self):
        async with self.session() as session:
            source = await self.source(session)
            problem = await self.entity(session, source)
            person = await self.entity(session, source, 'Ada', 'Entity', category='person')
            await self.call(session, 'link_node', source=person, target=problem, relation='OWNS',
                            source_id=source, quote='Ada owns Delays', first_hand=False)
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.query('MATCH ()-[r:OWNS]->() SET r.review = $review', {'review': 'approved'})
            await self.error(session, 'link_node', 'reviewed relationship', source=person, target=problem,
                             relation='OWNS', source_id=source, quote='Ada owns Delays', first_hand=True)
            with workspace.open_graph(self.client) as graph:
                self.assertFalse(graph.query('MATCH ()-[r:OWNS]->() RETURN r.first_hand AS value')[0]['value'])

    async def test_invalid_stores_fail_instead_of_becoming_empty(self):
        workspace.graph_path(self.client).write_text('not a Relate directory')
        async with self.session() as session:
            await self.error(session, 'find_nodes', 'Expected a Relate directory')
            await self.error(session, 'get_context', 'Expected a Relate directory')
            await self.error(session, 'get_sources', 'Expected a Relate directory', nodes=[str(uuid4())])
            await self.error(session, 'inspect', 'Expected a Relate directory', section='stage')
            await self.error(session, 'add_node', 'Expected a Relate directory', name='Notes', type='source',
                             meta={'kind': 'document', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Test'})
        with self.assertRaises(FileNotFoundError):
            create_server(self.client / 'missing')
        with self.assertRaises(ValueError):
            create_server(workspace.graph_path(self.client))

    async def test_source_snapshots_cursor_misuse_and_workspace_isolation(self):
        body = 'Zażółć 🧭 "evidence"\\line\n' * 2000
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Long notes', TYPES.SOURCE, {
                'kind': 'document', 'body': body, 'date': '2026-11-14', 'provenance': 'Original',
            }).id
        server = create_server(self.client, read_max_bytes=8192)
        other_client = Path(self.temp.name) / 'other'
        other_client.mkdir()
        async with self.session(server) as session:
            page = await self.call(session, 'get_sources', nodes=[source])
            cursor = page['next_cursor']
            self.assertIsNotNone(cursor)
            self.assertLessEqual(response_size(page), 8192)
            await self.error(session, 'get_context', 'cursor', cursor=cursor)
            await self.error(session, 'get_sources', 'cursor', nodes=[source], cursor=cursor)
            await self.error(session, 'get_sources', 'cursor', cursor='not-a-cursor')
            await self.error(session, 'get_sources', 'cursor', cursor=f'{uuid4()}.{uuid4()}')
            async with self.session(create_server(other_client)) as other:
                await self.error(other, 'get_sources', 'workspace', cursor=cursor)
                self.assertFalse(workspace.exists(other_client))
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(source, {'body': 'Replacement text', 'name': 'Fresh notes'})
            fresh = await self.call(session, 'get_sources', nodes=[source])
            self.assertEqual(fresh['sources'][0]['body'], 'Replacement text')
            parts = list(page['sources'])
            pages = 0
            while page['next_cursor']:
                page = await self.call(session, 'get_sources', cursor=page['next_cursor'])
                self.assertLessEqual(response_size(page), 8192)
                parts.extend(page['sources'])
                pages += 1
                self.assertLess(pages, 200)
            offset = 0
            for part in parts:
                self.assertEqual(part['id'], source)
                self.assertEqual(part['name'], 'Long notes')
                self.assertEqual(part['offset'], offset)
                self.assertEqual(part['length'], len(body))
                offset += len(part['body'])
            self.assertEqual(''.join(part['body'] for part in parts), body)
            await self.error(session, 'get_sources', 'cursor', cursor=cursor)

    async def test_context_source_cursor_keeps_snapshot(self):
        body = 'Original evidence 🧭. ' * 4000
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Notes', TYPES.SOURCE, {
                'kind': 'document', 'body': body, 'date': '2026-11-14', 'provenance': 'Original',
            }).id
        async with self.session() as session:
            context = await self.call(session, 'get_context', nodes=[source])
            cursor = context['coverage']['sources_cursor']
            self.assertIsNotNone(cursor)
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(source, {'body': 'New evidence'})
            parts = []
            pages = 0
            while cursor:
                page = await self.call(session, 'get_sources', cursor=cursor)
                parts.extend(page['sources'])
                cursor = page['next_cursor']
                pages += 1
                self.assertLess(pages, 100)
            self.assertEqual(''.join(part['body'] for part in parts), body)
            self.assertEqual((await self.call(session, 'get_sources', nodes=[source]))['sources'][0]['body'],
                             'New evidence')

    async def test_context_pages_keep_node_snapshot(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Notes', TYPES.SOURCE, {
                'kind': 'document', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Original',
            }).id
            ids = [graph.add_node('Acme', TYPES.PROBLEM, {'description': 'original ' * 180},
                                  source=source, quote='Acme').id for _ in range(16)]
        async with self.session(create_server(self.client, read_max_bytes=8192)) as session:
            page = await self.call(session, 'get_context')
            self.assertIsNotNone(page['next_cursor'])
            original = list(page['nodes'])
            with Graph(workspace.graph_path(self.client)) as graph:
                for node in ids:
                    graph.update_node(node, {'name': 'Renamed'})
            pages = 0
            while page['next_cursor']:
                page = await self.call(session, 'get_context', cursor=page['next_cursor'])
                original.extend(page['nodes'])
                self.assertLessEqual(response_size(page), 8192)
                pages += 1
                self.assertLess(pages, 100)
            self.assertEqual({node['id'] for node in original}, set(ids))
            self.assertTrue(all(node['name'] == 'Acme' for node in original))
            fresh = await self.call(session, 'find_nodes', name='Renamed')
            self.assertEqual({node['id'] for node in fresh['nodes']}, set(ids))

    async def test_snapshot_capacity_completion_idle_expiry_and_shutdown(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Notes', TYPES.SOURCE, {
                'kind': 'document', 'body': 'Evidence 🧭 ' * 1200,
                'date': '2026-11-14', 'provenance': 'Original',
            }).id
        now = [0.0]
        reads = ReadSessions(self.client, max_bytes=8192, capacity=1, ttl=0.04,
                             clock=lambda: now[0])
        async with reads.lifespan():
            with self.assertRaises(ValueError):
                await reads.read('get_sources', nodes=[str(uuid4())])
            self.assertEqual(await reads.active_count(), 0)
            tiny = ReadSessions(self.client, max_bytes=1)
            async with tiny.lifespan():
                with self.assertRaises(ValueError):
                    await tiny.read('get_sources', nodes=[source])
                self.assertEqual(await tiny.active_count(), 0)
            page = await reads.read('get_sources', nodes=[source])
            self.assertEqual(await reads.active_count(), 1)
            with self.assertRaisesRegex(ValueError, 'capacity'):
                await reads.read('get_context')
            while page['next_cursor']:
                page = await reads.read('get_sources', cursor=page['next_cursor'])
            self.assertEqual(await reads.active_count(), 0)
            page = await reads.read('get_sources', nodes=[source])
            expired = page['next_cursor']
            now[0] = 1.0
            # No read request triggers expiry: only the lifespan's idle timer can close it.
            async with asyncio.timeout(2):
                while await reads.active_count():
                    await asyncio.sleep(0.01)
            with self.assertRaisesRegex(ValueError, 'expired'):
                await reads.read('get_sources', cursor=expired)
            pending = (await reads.read('get_sources', nodes=[source]))['next_cursor']
        with self.assertRaisesRegex(RuntimeError, 'not running'):
            await reads.read('get_sources', cursor=pending)
        async with reads.lifespan():
            self.assertEqual(await reads.active_count(), 0)
            with self.assertRaisesRegex(ValueError, 'cursor'):
                await reads.read('get_sources', cursor=pending)
            self.assertIsNotNone((await reads.read('get_sources', nodes=[source]))['next_cursor'])

    async def test_mcp_shutdown_invalidates_pending_cursor(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Notes', TYPES.SOURCE, {
                'kind': 'document', 'body': 'Evidence ' * 10000,
                'date': '2026-11-14', 'provenance': 'Original',
            }).id
        async with self.session() as session:
            cursor = (await self.call(session, 'get_sources', nodes=[source]))['next_cursor']
            self.assertIsNotNone(cursor)
        async with self.session() as session:
            await self.error(session, 'get_sources', 'cursor', cursor=cursor)
            self.assertIsNotNone((await self.call(session, 'get_sources', nodes=[source]))['next_cursor'])

    async def test_stdio_launch_from_unrelated_directory(self):
        elsewhere = Path(self.temp.name) / 'elsewhere'
        elsewhere.mkdir()
        parameters = StdioServerParameters(
            command='uv', args=['run', '--directory', str(FRAMEWORK), 'python',
                                '-m', 'tools.mcp', str(self.client)],
            cwd=str(elsewhere),
        )
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=30)) as session:
                initialized = await session.initialize()
                self.assertEqual(initialized.serverInfo.name, 'offdesk')
                self.assertEqual({tool.name for tool in (await session.list_tools()).tools}, TOOLS)
                source = await self.source(session)
                company = await self.entity(session, source, 'Acme', 'Entity', category='company')
                self.assertEqual((await self.call(session, 'get_context', nodes=[company]))['nodes'][0]['name'], 'Acme')
                self.assertEqual((await self.call(session, 'get_sources', nodes=[source]))['sources'][0]['body'], BODY)
                self.assertEqual((await self.call(session, 'inspect', section='stage'))['company'], 'Acme')
        with workspace.open_graph(self.client) as graph:
            self.assertEqual(AgentContext(graph).get_sources(nodes=[source])['sources'][0]['body'], BODY)
        self.assertFalse((elsewhere / 'graph').exists())

    async def test_string_aliases_match_in_find_nodes_and_get_context(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Visit', TYPES.SOURCE, {
                'kind': 'document', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Notes',
            }).id
            sys_node = graph.add_node('Estimating Suite', TYPES.ENTITY, {'category': 'system'},
                                      source=source, quote='Acme employs Ada.').id
            # Legacy/imported nodes can carry aliases as a plain STRING rather than LIST<STRING>.
            graph.query('MATCH (n:FdeNode {id: $id}) SET n.aliases = $aliases',
                        {'id': sys_node, 'aliases': 'Kosztorysant, kosztorys'})
        async with self.session() as session:
            found = await self.call(session, 'find_nodes', name='kosztorysant')
            self.assertEqual([n['id'] for n in found['nodes']], [sys_node])
            self.assertEqual(found['nodes'][0]['aliases'], ['Kosztorysant, kosztorys'])
            ctx = await self.call(session, 'get_context', query='kosztorysant')
            self.assertIn(sys_node, {n['id'] for n in ctx['nodes']})


if __name__ == '__main__':
    unittest.main()
