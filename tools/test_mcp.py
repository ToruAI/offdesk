"""MCP protocol checks against temporary real Relate stores (no graph/SDK mocks)."""
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_connected_server_and_client_session

from tools import workspace
from tools.mcp_server import create_server
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph
from tools.ontology.reader import GraphReader


FRAMEWORK = Path(__file__).resolve().parents[1]
TOOLS = {'get_schema', 'find_nodes', 'get_node', 'get_source', 'inspect',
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
    async def session(self):
        async with create_connected_server_and_client_session(
                self.server, read_timeout_seconds=timedelta(seconds=30)) as session:
            yield session

    async def call(self, session, tool, **arguments):
        result = await session.call_tool(tool, arguments)
        self.assertFalse(result.isError, result.content)
        self.assertIsInstance(result.structuredContent, dict)
        return result.structuredContent

    async def error(self, session, tool, text, **arguments):
        result = await session.call_tool(tool, arguments)
        self.assertTrue(result.isError, result)
        self.assertIn(text, ' '.join(getattr(item, 'text', '') for item in result.content))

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
            self.assertEqual((await self.call(session, 'inspect', section='stage'))['stage'], 'start')
            self.assertEqual((await self.call(session, 'inspect', section='integrity'))['errors'], [])
            await self.call(session, 'inspect', section='gaps')
            await self.call(session, 'inspect', section='poc')
            await self.error(session, 'inspect', 'section', section='unknown')
        self.assertFalse(workspace.exists(self.client))

    async def test_creation_evidence_reads_and_fresh_connections(self):
        async with self.session() as session:
            await self.error(session, 'add_node', 'consent', name='Interview', type='source', meta={
                'kind': 'interview', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Visit',
            })
            source = await self.source(session)
            await self.error(session, 'add_node', 'source and quote', name='Acme', type='company', meta={})
            await self.error(session, 'add_node', 'quote found', name='Acme', type='company',
                             meta={}, source=source, quote='Invented evidence')
            company = await self.entity(session, source, 'Acme', 'company', aliases=['ALTERNATE'])
            other = await self.entity(session, source, 'Acme', 'company')
            self.assertNotEqual(company, other)
            found = await self.call(session, 'find_nodes', name='alternate', type='company')
            self.assertEqual([node['id'] for node in found['nodes']], [company])
            page = await self.call(session, 'find_nodes', type='company', limit=1)
            next_page = await self.call(session, 'find_nodes', type='company', limit=1, offset=page['next_offset'])
            self.assertEqual({page['nodes'][0]['id'], next_page['nodes'][0]['id']}, {company, other})
            self.assertIsNone(next_page['next_offset'])
            source_page = await self.call(session, 'get_source', node=source, limit=7)
            rest = await self.call(session, 'get_source', node=source, offset=source_page['next_offset'])
            self.assertEqual(source_page['body'] + rest['body'], BODY)
            self.assertNotIn('body', source_page['node']['properties'])
            self.assertIsNone(rest['next_offset'])
            await self.error(session, 'get_source', 'source', node=company)
            await self.error(session, 'get_node', 'UUID', node='Acme')
            problem = await self.entity(session, source)
            value = await self.value(session, source, problem)
            await self.error(session, 'add_value', 'already has', problem=problem, kind='annual_loss',
                             meta={'low': 1, 'high': 2, 'unit': 'PLN', 'author': 'agent', 'basis': 'estimate'},
                             source=source, quote='10 to 20 PLN')
            person = await self.entity(session, source, 'Ada', 'person')
            await self.call(session, 'link_node', source=person, target=problem, relation='OWNS',
                            source_id=source, quote='Ada owns Delays', first_hand=True)
            await self.error(session, 'link_node', 'Invalid endpoints', source=company, target=problem,
                             relation='OWNS', source_id=source, quote='Acme')
            await self.error(session, 'link_node', 'quote found', source=person, target=problem,
                             relation='OWNS', source_id=source, quote='Unstated ownership')
            detail = await self.call(session, 'get_node', node=problem)
            self.assertEqual(detail['node']['id'], problem)
            self.assertTrue(any(edge['type'] == 'OWNS' and edge['direction'] == 'incoming'
                                for edge in detail['relationships']))
            self.assertTrue(any(edge['type'] == 'HAS_VALUE' and edge['target']['id'] == value
                                for edge in detail['relationships']))
            citation = next(edge for edge in detail['relationships'] if edge['type'] == 'SOURCED_FROM')
            self.assertEqual(citation['properties']['quote'], 'Delays')
            self.assertNotIn('body', citation['target']['properties'])
            self.assertEqual((await self.call(session, 'inspect', section='integrity'))['errors'], [])
            self.assertTrue((await self.call(session, 'inspect', section='gaps'))['gaps'])
            self.assertEqual((await self.call(session, 'inspect', section='poc'))['poc'][0]['id'], problem)
            # An external writer can acquire the store after each completed MCP call.
            with Graph(workspace.graph_path(self.client)) as graph:
                graph.update_node(company, {'name': 'Renamed'})
            self.assertEqual((await self.call(session, 'get_node', node=company))['node']['name'], 'Renamed')
            await self.call(session, 'update_node', node=company, changes={'name': 'Again'})
            with workspace.open_graph(self.client) as graph:
                self.assertEqual(GraphReader(graph).get_node(company)['node']['name'], 'Again')

    async def test_review_and_verification_boundaries(self):
        async with self.session() as session:
            source = await self.source(session)
            problem = await self.entity(session, source)
            value = await self.value(session, source, problem)
            for changes in ({'review': 'approved'}, {'review': 'proposed'}, {'review': None},
                            {'verdict': 'confirmed'}, {'verified_by': 'FDE'},
                            {'verification_source': source}, {'verification_quote': '10 to 20 PLN'}):
                await self.error(session, 'update_node', 'Agents cannot', node=value, changes=changes)
            await self.error(session, 'add_node', 'Agents cannot', name='Acme', type='company',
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
            person = await self.entity(session, source, 'Ada', 'person')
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
            await self.error(session, 'inspect', 'Expected a Relate directory', section='stage')
            await self.error(session, 'add_node', 'Expected a Relate directory', name='Notes', type='source',
                             meta={'kind': 'document', 'body': BODY, 'date': '2026-11-14', 'provenance': 'Test'})
        with self.assertRaises(FileNotFoundError):
            create_server(self.client / 'missing')
        with self.assertRaises(ValueError):
            create_server(workspace.graph_path(self.client))

    async def test_stdio_launch_from_unrelated_directory(self):
        elsewhere = Path(self.temp.name) / 'elsewhere'
        elsewhere.mkdir()
        parameters = StdioServerParameters(
            command='uv', args=['run', '--project', str(FRAMEWORK), 'python',
                                str(FRAMEWORK / 'tools' / 'mcp_server.py'), str(self.client)],
            cwd=str(elsewhere),
        )
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=30)) as session:
                initialized = await session.initialize()
                self.assertEqual(initialized.serverInfo.name, 'fde')
                self.assertEqual({tool.name for tool in (await session.list_tools()).tools}, TOOLS)
                source = await self.source(session)
                company = await self.entity(session, source, 'Acme', 'company')
                self.assertEqual((await self.call(session, 'get_node', node=company))['node']['name'], 'Acme')
                self.assertEqual((await self.call(session, 'inspect', section='integrity'))['errors'], [])
        with workspace.open_graph(self.client) as graph:
            self.assertEqual(GraphReader(graph).get_source(source)['body'], BODY)
        self.assertFalse((elsewhere / 'graph').exists())


if __name__ == '__main__':
    unittest.main()
