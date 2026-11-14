"""Run the graph contract checks: uv run python -m tools.ontology.test_graph"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import relate

from .enums import RELATIONS, TYPES
from .graph import Graph
from .node import GraphNode


class GraphNodeTest(unittest.TestCase):
    def test_constructor_enforces_new_node_rules_without_mutating_metadata(self):
        meta = {'role': 'CFO'}
        node = GraphNode('Ada', TYPES.PERSON, meta, source='visit', quote='Observation.')
        self.assertEqual(node.properties, {
            'role': 'CFO', 'name': 'Ada', 'id': node.id, 'review': 'proposed',
        })
        self.assertEqual(meta, {'role': 'CFO'})
        self.assertNotEqual(
            node.id,
            GraphNode('Ada', TYPES.PERSON, meta, source='visit', quote='Observation.').id,
        )

        for changes in ({'id': 'injected'}, {'name': 'Other'}, {'type': 'source'},
                        {'review': 'approved'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                GraphNode('Ada', TYPES.PERSON, changes, source='visit', quote='Observation.')

        for source, quote in ((None, None), ('visit', ' '), (None, 'Observation.')):
            with self.subTest(source=source, quote=quote), self.assertRaises(ValueError):
                GraphNode('Ada', TYPES.PERSON, {}, source=source, quote=quote)


class ConnectTest(unittest.TestCase):
    def assert_keys(self, conn):
        for type in TYPES:
            with self.subTest(type=type):
                params = {'type': type, 'name': 'first', 'id': f'{type}-first'}
                conn.execute('CREATE (n:$($type) {name: $name, id: $id})', params)

                for changes in ({'id': 'second'}, {'name': 'second'}):
                    with self.assertRaises(relate.IntegrityError):
                        conn.execute(
                            'CREATE (n:$($type) {name: $name, id: $id})',
                            {**params, **changes},
                        )

                for query in ('CREATE (n:$($type) {name: "second"})',
                              'CREATE (n:$($type) {id: "second"})'):
                    with self.assertRaises(relate.IntegrityError):
                        conn.execute(query, {'type': type})

    def test_memory_connection_initializes_all_keys(self):
        with Graph() as graph:
            self.assert_keys(graph._conn)

    def test_new_file_and_directory_stores_persist_keys(self):
        with TemporaryDirectory() as tmp:
            empty = Path(tmp) / 'empty'
            empty.mkdir()

            for path in (Path(tmp) / 'graph.rl', Path(tmp) / 'graph', empty):
                with self.subTest(path=path):
                    with Graph(path) as graph:
                        self.assert_keys(graph._conn)

                    with Graph(path) as graph:
                        with self.assertRaises(relate.IntegrityError):
                            graph._conn.execute("CREATE (:company {name:'first', id:'duplicate'})")

                    with Graph(path, read_only=True) as graph:
                        self.assertEqual([n.name for n in graph.find_nodes()], ['first'] * len(TYPES))

                        with self.assertRaises(relate.OperationalError):
                            graph.add_node('second', TYPES.SOURCE, {})

    def test_existing_store_is_not_initialized_or_changed(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'existing.rl'
            with relate.connect(str(path)) as conn:
                conn.execute("CREATE (:company {name:'same'}), (:company {name:'same'})")

            with Graph(path) as graph:
                rows = graph._conn.execute('MATCH (n:company) RETURN n.name AS name').data()
                self.assertEqual(rows, [{'name': 'same'}, {'name': 'same'}])

                self.assertEqual([node.name for node in graph.find_nodes()], ['same', 'same'])

    def test_read_only_does_not_create_missing_store(self):
        with TemporaryDirectory() as tmp:
            for path in (Path(tmp) / 'missing.rl', Path(tmp) / 'missing'):
                with self.subTest(path=path):
                    with self.assertRaises(relate.OperationalError):
                        Graph(path, read_only=True)

                    self.assertFalse(path.exists())


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.graph = self.enterContext(Graph())
        self.conn = self.graph._conn
        self.evidence = self.graph.add_node('visit-1', TYPES.SOURCE, {
            'title': 'Visit', 'kind': 'interview',
            '_body': 'First observation. Second observation.',
        })

    def add(self, name, type, **meta):
        return self.graph.add_node(name, type, meta,
                                   source=self.evidence.id, quote='First observation.')

    def count(self, pattern):
        return self.conn.execute(f'MATCH {pattern} RETURN count(*) AS n').single()['n']


class AddNodeTest(GraphTest):
    def test_creates_sourced_node_with_properties_and_no_duplicate_type(self):
        node = self.add('Acme', TYPES.COMPANY, title='Acme Ltd', summary='Client')
        self.assertIsInstance(node, GraphNode)
        self.assertEqual((node.properties['title'], node.properties['review']), ('Acme Ltd', 'proposed'))
        self.assertEqual(node.type, 'company')
        evidence = self.conn.execute(
            'MATCH (:company)-[r:SOURCED_FROM]->(s:source) RETURN r.quote AS quote, s.name AS name'
        ).single()
        self.assertEqual(dict(evidence), {'quote': 'First observation.', 'name': 'visit-1'})

    def test_source_bootstraps_without_self_evidence(self):
        self.assertEqual(self.evidence.properties['_body'], 'First observation. Second observation.')
        self.assertEqual(self.count('(:source)-[]->()'), 0)

    def test_invalid_evidence_creates_nothing(self):
        wrong_type = self.add('Acme', TYPES.COMPANY)
        missing = self.graph.add_node('removed', TYPES.SOURCE, {})
        self.conn.execute('MATCH (n {id: $id}) DELETE n', {'id': missing.id})
        for source, quote in (
            (None, None), (self.evidence, ''), (self.evidence, '   '),
            (self.evidence, None), (None, 'First observation.'),
            (missing, 'First observation.'), (wrong_type, 'First observation.'),
        ):
            source_id = source.id if source is not None else None
            with self.subTest(source=source_id, quote=quote), self.assertRaises(ValueError):
                self.graph.add_node('Ada', TYPES.PERSON, {}, source=source_id, quote=quote)
        self.assertEqual(self.graph.find_nodes(name='Ada'), [])
        self.assertEqual(self.count('()-[:SOURCED_FROM]->()'), 1)

    def test_new_nodes_cannot_start_approved(self):
        with self.assertRaises(ValueError):
            self.add('Ada', TYPES.PERSON, review='approved')
        self.assertEqual(self.graph.find_nodes(name='Ada'), [])

    def test_rejects_unknown_type(self):
        for type in ('entity', 'invented'):
            with self.subTest(type=type), self.assertRaises(ValueError):
                self.add('Ada', type)
        self.assertEqual(self.count('(n)'), 1)

    def test_stores_quotes_in_name_verbatim(self):
        name = "O'Brien\") DETACH DELETE n //"
        self.add('Acme', TYPES.COMPANY)
        self.add(name, TYPES.PERSON)
        self.assertEqual([n.name for n in self.graph.find_nodes(type=TYPES.PERSON)], [name])
        self.assertEqual(self.count('(n)'), 3)

    def test_replay_preserves_review_properties_and_distinct_quotes(self):
        first = self.add('John', TYPES.PERSON, role='CFO')
        self.graph.update_node(first.id, {'review': 'approved'})
        for _ in range(2):
            second = self.graph.add_node('John', TYPES.PERSON, {'role': 'CEO'},
                                         source=self.evidence.id, quote='Second observation.')
        self.assertEqual(first.id, second.id)
        self.assertEqual((second.properties['role'], second.properties['review']), ('CFO', 'approved'))
        quotes = self.conn.execute(
            'MATCH (:person)-[r:SOURCED_FROM]->() RETURN r.quote AS quote ORDER BY quote'
        ).data()
        self.assertEqual(quotes, [{'quote': 'First observation.'}, {'quote': 'Second observation.'}])
        self.assertEqual(self.count('(n:person)'), 1)

    def test_native_keys_reject_duplicate_and_missing_names(self):
        self.add('John', TYPES.PERSON)
        for query in ("CREATE (:person {name:'John', id:'duplicate'})",
                      'CREATE (:person {id:"missing-name", role:"CFO"})'):
            with self.subTest(query=query), self.assertRaises(relate.IntegrityError):
                self.conn.execute(query)
        self.add('John', TYPES.SYSTEM)
        self.assertEqual(sorted(n.type for n in self.graph.find_nodes(name='John')),
                         ['person', 'system'])


class LinkNodeTest(GraphTest):
    def test_links_found_nodes_and_reuses_edge_without_losing_properties(self):
        self.add('John', TYPES.PERSON)
        self.add('John', TYPES.SYSTEM)
        source = self.graph.find_nodes(name='John', type=TYPES.PERSON)[0]
        target = self.graph.find_nodes(name='John', type=TYPES.SYSTEM)[0]
        returned = self.graph.link_node(source.id, target.id, RELATIONS.USES)
        self.conn.execute("MATCH ()-[r:USES]->() SET r.note = 'visit 1'")
        self.graph.link_node(source.id, target.id, RELATIONS.USES)
        self.assertIsInstance(returned, GraphNode)
        self.assertEqual(returned, source)
        edge = self.conn.execute(
            'MATCH (a)-[r:USES]->(b) '
            'RETURN a.id AS a, b.id AS b, r.note AS note'
        ).single()
        self.assertEqual(dict(edge), {'a': source.id, 'b': target.id, 'note': 'visit 1'})
        self.graph.link_node(source.id, target.id, RELATIONS.OWNS)
        self.assertEqual(self.count('()-[:USES]->()'), 1)
        self.assertEqual(self.count('()-[:OWNS]->()'), 1)

    def test_rejects_unknown_relation_without_writing(self):
        source = self.add('Ada', TYPES.PERSON)
        for relation in ('invented', 'ADRESSES', 'MONEY_FLOW'):
            with self.subTest(relation=relation), self.assertRaises(ValueError):
                self.graph.link_node(source.id, self.evidence.id, relation)
        self.assertEqual(self.count('()-[]->()'), 1)

    def test_deleted_endpoint_does_not_create_nodes_or_links(self):
        for missing_type in (TYPES.PERSON, TYPES.COMPANY):
            source = self.add('Ada', TYPES.PERSON)
            target = self.add('Acme', TYPES.COMPANY)
            self.conn.execute('MATCH (n:$($type)) DETACH DELETE n', {'type': missing_type})
            with self.assertRaisesRegex(ValueError, 'must both exist'):
                self.graph.link_node(source.id, target.id, RELATIONS.WORKS_IN)
            self.assertEqual(self.count('()-[:WORKS_IN]->()'), 0)

    def test_evidence_links_preserve_quotes_and_validate_target(self):
        node = self.add('Ada', TYPES.PERSON)
        for quote in ('Second observation.', 'Second observation.'):
            self.graph.link_node(node.id, self.evidence.id, RELATIONS.SOURCED_FROM, quote=quote)
        self.assertEqual(self.count('()-[:SOURCED_FROM]->()'), 2)
        for target, quote in ((node, 'First observation.'), (self.evidence, None),
                              (self.evidence, ' ')):
            with self.subTest(target=target, quote=quote), self.assertRaises(ValueError):
                self.graph.link_node(node.id, target.id, RELATIONS.SOURCED_FROM, quote=quote)
        self.assertEqual(self.count('()-[:SOURCED_FROM]->()'), 2)

    def test_money_endpoints_and_addresses_use_domain_vocabulary(self):
        flow = self.add('Payment', TYPES.MONEY_FLOW)
        company = self.add('Client', TYPES.COMPANY)
        service = self.add('Installation', TYPES.SERVICE)
        solution = self.add('Checklist', TYPES.SOLUTION)
        problem = self.add('Rework', TYPES.PROBLEM)
        self.graph.link_node(flow.id, company.id, RELATIONS.FROM)
        self.graph.link_node(flow.id, service.id, RELATIONS.TO)
        self.graph.link_node(solution.id, problem.id, RELATIONS.ADDRESSES)
        rows = self.conn.execute(
            'MATCH (m:money_flow)-[r]->(t) WHERE NOT t:source '
            'RETURN type(r) AS rel, t.name AS target ORDER BY rel'
        ).data()
        self.assertEqual(rows, [{'rel': 'FROM', 'target': 'Client'}, {'rel': 'TO', 'target': 'Installation'}])
        self.assertEqual(self.count('(:solution)-[:ADDRESSES]->(:problem)'), 1)


class FindNodesTest(GraphTest):
    def setUp(self):
        super().setUp()
        acme = self.add('Acme', TYPES.COMPANY)
        sales = self.add('Sales', TYPES.DEPARTMENT)
        field_sales = self.add('Field Sales', TYPES.DEPARTMENT)
        john = self.add('John', TYPES.PERSON)
        self.add('John', TYPES.SYSTEM)
        self.graph.link_node(sales.id, acme.id, RELATIONS.PART_OF)
        self.graph.link_node(field_sales.id, sales.id, RELATIONS.PART_OF)
        self.graph.link_node(john.id, field_sales.id, RELATIONS.WORKS_IN)

    def find(self, **filters):
        return [n.name for n in self.graph.find_nodes(**filters)]

    def test_name_and_type(self):
        nodes = self.graph.find_nodes(name='John', type=TYPES.PERSON)
        self.assertIsInstance(nodes[0], GraphNode)
        self.assertEqual([(n.name, n.type) for n in nodes], [('John', TYPES.PERSON)])

    def test_name_only_returns_every_type(self):
        self.assertEqual([n.type for n in self.graph.find_nodes(name='John')], ['person', 'system'])

    def test_type_only(self):
        self.assertEqual(self.find(type=TYPES.DEPARTMENT), ['Field Sales', 'Sales'])

    def test_no_filters_returns_every_node_sorted_by_name(self):
        self.assertEqual(self.find(), ['Acme', 'Field Sales', 'John', 'John', 'Sales', 'visit-1'])

    def test_no_match_returns_empty_list(self):
        self.assertEqual(self.graph.find_nodes(name='Nobody'), [])

    def test_related_to_follows_any_relation_over_many_hops(self):
        self.assertEqual(self.find(related_to='Acme'), ['Field Sales', 'John', 'Sales'])

    def test_relation_must_match_every_hop(self):
        self.assertEqual(self.find(related_to='Acme', relation=RELATIONS.PART_OF), ['Field Sales', 'Sales'])

    def test_related_to_combines_with_type(self):
        self.assertEqual(self.find(related_to='Acme', type=TYPES.PERSON), ['John'])

    def test_links_are_followed_forward_only(self):
        self.assertEqual(self.find(related_to='John'), [])

    def test_cycle_returns_each_node_once(self):
        self.conn.execute("MATCH (a {name:'Acme'}), (f {name:'Field Sales'}) CREATE (a)-[:FEEDS]->(f)")
        self.assertEqual(self.find(related_to='Acme'), ['Acme', 'Field Sales', 'John', 'Sales'])

    def test_relation_without_related_to_raises(self):
        with self.assertRaises(ValueError):
            self.graph.find_nodes(relation=RELATIONS.PART_OF)


class UpdateNodeTest(GraphTest):
    def setUp(self):
        super().setUp()
        acme = self.add('Acme', TYPES.COMPANY)
        self.john = self.add('John', TYPES.PERSON)
        self.add('John', TYPES.SYSTEM)
        self.john = self.graph.find_nodes(name='John', type=TYPES.PERSON)[0]
        self.graph.link_node(self.john.id, acme.id, RELATIONS.WORKS_IN)
        self.conn.execute("MATCH ()-[r:WORKS_IN]->() SET r.note = 'visit 1'")
        self.john = self.graph.find_nodes(name='John', type=TYPES.PERSON)[0]

    def test_sets_and_removes_properties(self):
        john = self.graph.update_node(self.john.id, {'name': 'Johnny', 'role': 'CFO'})
        self.assertIsInstance(john, GraphNode)
        self.assertEqual(john.type, self.john.type)
        self.assertEqual(john.properties, {
            **self.john.properties, 'name': 'Johnny', 'role': 'CFO',
        })
        john = self.graph.update_node(john.id, {'role': None})
        self.assertEqual(john.type, self.john.type)
        self.assertEqual(john.properties, {
            **self.john.properties, 'name': 'Johnny',
        })

    def test_type_change_moves_label_without_storing_type(self):
        john = self.graph.update_node(self.john.id, {'type': TYPES.PROCESS})
        self.assertEqual(john.type, 'process')
        self.assertEqual(john.id, self.john.id)
        self.assertEqual(self.graph.find_nodes(type=TYPES.PERSON), [])

    def test_invalid_type_changes_leave_node_unchanged(self):
        for changes in ({'type': 'invented', 'name': 'Johnny'}, {'type': 'source'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.update_node(self.john.id, changes)
        self.assertEqual(self.graph.find_nodes(type=TYPES.PERSON)[0], self.john)
        with self.assertRaises(ValueError):
            self.graph.update_node(self.evidence.id, {'type': 'person'})

    def test_missing_node_raises_without_creating_anything(self):
        self.conn.execute('MATCH (n {id: $id}) DETACH DELETE n',
                          {'id': self.john.id})
        before = self.graph.find_nodes()
        with self.assertRaises(ValueError):
            self.graph.update_node(self.john.id, {'name': 'Johnny'})
        self.assertEqual(self.graph.find_nodes(), before)

    def test_changes_only_that_node_and_keeps_links(self):
        self.graph.update_node(self.john.id, {'name': 'Johnny'})
        self.assertEqual([n.type for n in self.graph.find_nodes(name='John')], ['system'])
        edge = self.conn.execute(
            'MATCH (a)-[r:WORKS_IN]->(b) RETURN a.name AS a, r.note AS note, b.name AS b'
        ).single()
        self.assertEqual(dict(edge), {'a': 'Johnny', 'note': 'visit 1', 'b': 'Acme'})
        self.assertEqual(self.count('(:person)-[:SOURCED_FROM]->(:source)'), 1)

    def test_identity_constraint_failure_rolls_back_entire_update(self):
        self.add('Jane', TYPES.PERSON)
        for changes in ({'type': TYPES.SYSTEM, 'role': 'CEO'}, {'name': 'Jane', 'review': 'approved'},
                        {'name': None}):
            with self.subTest(changes=changes), self.assertRaises(relate.IntegrityError):
                self.graph.update_node(self.john.id, changes)
            current = self.graph.find_nodes(name='John', type=TYPES.PERSON)[0]
            self.assertEqual(current, self.john)
            self.assertEqual(self.count('(:person)-[:WORKS_IN]->(:company)'), 1)


class StoredNodeTest(GraphTest):
    def test_reads_native_properties_without_decoding_them(self):
        properties = {
            'body': 'Native body',
            '_body': 'Separate property',
            'value_annual_loss_evidence': 'not JSON',
            'value_annual_loss_low': 1000,
            'tags': ['visit', 'rework'],
        }
        problem = self.add('Rework', TYPES.PROBLEM, **properties)
        nodes = self.graph.find_nodes()
        loaded = next(node for node in nodes if node.id == problem.id)

        self.assertIsInstance(loaded, GraphNode)
        self.assertEqual(loaded, problem)
        self.assertEqual(loaded.properties, {
            **properties, 'id': problem.id, 'name': 'Rework', 'review': 'proposed',
        })
        stored = self.conn.execute(
            'MATCH (n:problem) RETURN properties(n) AS properties',
        ).single()['properties']
        self.assertEqual(loaded.properties, dict(stored))

    def test_application_ids_and_links_survive_rename_type_change_and_reopen(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'graph.rl'

            with Graph(path) as graph:
                source = graph.add_node('visit', TYPES.SOURCE, {'body': 'An observation.'})
                person = graph.add_node(
                    'Ada', TYPES.PERSON, {}, source=source.id, quote='An observation.',
                )
                renamed = graph.update_node(person.id, {'name': 'Operations', 'type': TYPES.DEPARTMENT})
                replacement = graph.add_node(
                    'Ada', TYPES.PERSON, {}, source=source.id, quote='An observation.',
                )

            with Graph(path, read_only=True) as graph:
                nodes = graph.find_nodes()
                stored = next(node for node in nodes if node.id == person.id)
                evidence = graph._conn.execute(
                    'MATCH (n {id: $id})-[r:SOURCED_FROM]->(s) '
                    'RETURN s.id AS source, r.quote AS quote', {'id': person.id},
                ).single()

            self.assertEqual(stored, renamed)
            self.assertNotEqual(replacement.id, person.id)
            self.assertEqual(dict(evidence), {'source': source.id, 'quote': 'An observation.'})

    def test_metadata_cannot_override_identity(self):
        for properties in ({'id': 'injected'}, {'name': 'Other'}, {'type': 'source'}):
            with self.subTest(properties=properties), self.assertRaises(ValueError):
                self.graph.add_node(
                    'Ada', TYPES.PERSON, properties,
                    source=self.evidence.id, quote='First observation.',
                )

        self.assertEqual(self.graph.find_nodes(name='Ada'), [])
        node = self.add('Ada', TYPES.PERSON)
        with self.assertRaises(ValueError):
            self.graph.update_node(node.id, {'id': 'injected'})
        self.assertEqual(self.graph.find_nodes(name='Ada'), [node])


if __name__ == '__main__':
    unittest.main()
