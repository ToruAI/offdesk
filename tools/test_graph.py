"""Run the graph contract checks: uv run python tools/test_graph.py"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import relate
from graph import RELATIONS, TYPES, add_node, connect, find_nodes, link_node, update_node


class ConnectTest(unittest.TestCase):
    def assert_keys(self, conn):
        for type in TYPES:
            with self.subTest(type=type):
                conn.execute('CREATE (n:$($type) {name: $name})', {'type': type, 'name': 'first'})

                with self.assertRaises(relate.IntegrityError):
                    conn.execute('CREATE (n:$($type) {name: $name})', {'type': type, 'name': 'first'})

                with self.assertRaises(relate.IntegrityError):
                    conn.execute('CREATE (n:$($type))', {'type': type})

    def test_memory_connection_initializes_all_keys(self):
        with connect() as conn:
            self.assert_keys(conn)

    def test_new_file_and_directory_stores_persist_keys(self):
        with TemporaryDirectory() as tmp:
            empty = Path(tmp) / 'empty'
            empty.mkdir()

            for path in (Path(tmp) / 'graph.rl', Path(tmp) / 'graph', empty):
                with self.subTest(path=path):
                    with connect(path) as conn:
                        self.assert_keys(conn)

                    with connect(path) as conn:
                        with self.assertRaises(relate.IntegrityError):
                            conn.execute("CREATE (:company {name:'first'})")

                    with connect(path, read_only=True) as conn:
                        rows = conn.execute('MATCH (n) RETURN n.name AS name').data()
                        self.assertEqual(rows, [{'name': 'first'} for _ in TYPES])

                        with self.assertRaises(relate.OperationalError):
                            conn.execute("CREATE (:company {name:'second'})")

    def test_existing_store_is_not_initialized_or_changed(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'existing.rl'
            with relate.connect(str(path)) as conn:
                conn.execute("CREATE (:company {name:'same'}), (:company {name:'same'})")

            with connect(path) as conn:
                rows = conn.execute('MATCH (n:company) RETURN n.name AS name').data()
                self.assertEqual(rows, [{'name': 'same'}, {'name': 'same'}])

    def test_read_only_does_not_create_missing_store(self):
        with TemporaryDirectory() as tmp:
            for path in (Path(tmp) / 'missing.rl', Path(tmp) / 'missing'):
                with self.subTest(path=path):
                    with self.assertRaises(relate.OperationalError):
                        connect(path, read_only=True)

                    self.assertFalse(path.exists())


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        self.addCleanup(self.conn.close)
        self.evidence = add_node(self.conn, 'visit-1', TYPES.SOURCE, {
            'kind': 'interview', 'body': 'First observation. Second observation.',
        })

    def add(self, name, type, **meta):
        return add_node(self.conn, name, type, meta,
                        source=self.evidence, quote='First observation.')

    def count(self, pattern):
        return self.conn.execute(f'MATCH {pattern} RETURN count(*) AS n').single()['n']


class AddNodeTest(GraphTest):
    def test_creates_sourced_node_with_properties_and_no_duplicate_type(self):
        node = self.add('Acme', TYPES.COMPANY, title='Acme Ltd', summary='Client')
        self.assertIsInstance(node, relate.Node)
        self.assertEqual((node['title'], node['review']), ('Acme Ltd', 'proposed'))
        self.assertEqual(node.labels, ['company'])
        self.assertNotIn('type', node.properties)
        evidence = self.conn.execute(
            'MATCH (:company)-[r:SOURCED_FROM]->(s:source) RETURN r.quote AS quote, s.name AS name'
        ).single()
        self.assertEqual(dict(evidence), {'quote': 'First observation.', 'name': 'visit-1'})

    def test_source_bootstraps_without_self_evidence(self):
        self.assertEqual(self.evidence['body'], 'First observation. Second observation.')
        self.assertEqual(self.count('(:source)-[]->()'), 0)

    def test_invalid_evidence_creates_nothing(self):
        wrong_type = self.add('Acme', TYPES.COMPANY)
        missing = add_node(self.conn, 'removed', TYPES.SOURCE, {})
        self.conn.execute('MATCH (n) WHERE elementId(n) = $id DELETE n', {'id': missing.element_id})
        for source, quote in (
            (None, None), (self.evidence, ''), (self.evidence, '   '),
            (self.evidence, None), (None, 'First observation.'),
            (missing, 'First observation.'), (wrong_type, 'First observation.'),
        ):
            with self.subTest(source=source, quote=quote), self.assertRaises(ValueError):
                add_node(self.conn, 'Ada', TYPES.PERSON, {}, source=source, quote=quote)
        self.assertEqual(find_nodes(self.conn, name='Ada'), [])
        self.assertEqual(self.count('()-[:SOURCED_FROM]->()'), 1)

    def test_new_nodes_cannot_start_approved(self):
        with self.assertRaises(ValueError):
            self.add('Ada', TYPES.PERSON, review='approved')
        self.assertEqual(find_nodes(self.conn, name='Ada'), [])

    def test_rejects_unknown_type(self):
        for type in ('entity', 'invented'):
            with self.subTest(type=type), self.assertRaises(ValueError):
                self.add('Ada', type)
        self.assertEqual(self.count('(n)'), 1)

    def test_stores_quotes_in_name_verbatim(self):
        name = "O'Brien\") DETACH DELETE n //"
        self.add('Acme', TYPES.COMPANY)
        self.add(name, TYPES.PERSON)
        self.assertEqual([n['name'] for n in find_nodes(self.conn, type=TYPES.PERSON)], [name])
        self.assertEqual(self.count('(n)'), 3)

    def test_replay_preserves_review_properties_and_distinct_quotes(self):
        first = self.add('John', TYPES.PERSON, role='CFO')
        update_node(self.conn, first, {'review': 'approved'})
        for _ in range(2):
            second = add_node(self.conn, 'John', TYPES.PERSON, {'role': 'CEO'},
                              source=self.evidence, quote='Second observation.')
        self.assertEqual(first.element_id, second.element_id)
        self.assertEqual((second['role'], second['review']), ('CFO', 'approved'))
        quotes = self.conn.execute(
            'MATCH (:person)-[r:SOURCED_FROM]->() RETURN r.quote AS quote ORDER BY quote'
        ).data()
        self.assertEqual(quotes, [{'quote': 'First observation.'}, {'quote': 'Second observation.'}])
        self.assertEqual(self.count('(n:person)'), 1)

    def test_native_keys_reject_duplicate_and_missing_names(self):
        self.add('John', TYPES.PERSON)
        for query in ("CREATE (:person {name:'John'})", 'CREATE (:person {role:"CFO"})'):
            with self.subTest(query=query), self.assertRaises(relate.IntegrityError):
                self.conn.execute(query)
        self.add('John', TYPES.SYSTEM)
        self.assertEqual(sorted(n.labels[0] for n in find_nodes(self.conn, name='John')),
                         ['person', 'system'])


class LinkNodeTest(GraphTest):
    def test_links_found_nodes_and_reuses_edge_without_losing_properties(self):
        self.add('John', TYPES.PERSON)
        self.add('John', TYPES.SYSTEM)
        source = find_nodes(self.conn, name='John', type=TYPES.PERSON)[0]
        target = find_nodes(self.conn, name='John', type=TYPES.SYSTEM)[0]
        returned = link_node(self.conn, source, target, RELATIONS.USES)
        self.conn.execute("MATCH ()-[r:USES]->() SET r.note = 'visit 1'")
        link_node(self.conn, source, target, RELATIONS.USES)
        self.assertEqual(returned.element_id, source.element_id)
        edge = self.conn.execute(
            'MATCH (a)-[r:USES]->(b) '
            'RETURN elementId(a) AS a, elementId(b) AS b, r.note AS note'
        ).single()
        self.assertEqual(dict(edge), {'a': source.element_id, 'b': target.element_id, 'note': 'visit 1'})
        link_node(self.conn, source, target, RELATIONS.OWNS)
        self.assertEqual(self.count('()-[:USES]->()'), 1)
        self.assertEqual(self.count('()-[:OWNS]->()'), 1)

    def test_rejects_unknown_relation_without_writing(self):
        source = self.add('Ada', TYPES.PERSON)
        for relation in ('invented', 'ADRESSES', 'MONEY_FLOW'):
            with self.subTest(relation=relation), self.assertRaises(ValueError):
                link_node(self.conn, source, self.evidence, relation)
        self.assertEqual(self.count('()-[]->()'), 1)

    def test_deleted_endpoint_does_not_create_nodes_or_links(self):
        for missing_type in (TYPES.PERSON, TYPES.COMPANY):
            source = self.add('Ada', TYPES.PERSON)
            target = self.add('Acme', TYPES.COMPANY)
            self.conn.execute('MATCH (n:$($type)) DETACH DELETE n', {'type': missing_type})
            with self.assertRaisesRegex(ValueError, 'must both exist'):
                link_node(self.conn, source, target, RELATIONS.WORKS_IN)
            self.assertEqual(self.count('()-[:WORKS_IN]->()'), 0)

    def test_evidence_links_preserve_quotes_and_validate_target(self):
        node = self.add('Ada', TYPES.PERSON)
        for quote in ('Second observation.', 'Second observation.'):
            link_node(self.conn, node, self.evidence, RELATIONS.SOURCED_FROM, quote=quote)
        self.assertEqual(self.count('()-[:SOURCED_FROM]->()'), 2)
        for target, quote in ((node, 'First observation.'), (self.evidence, None),
                              (self.evidence, ' ')):
            with self.subTest(target=target, quote=quote), self.assertRaises(ValueError):
                link_node(self.conn, node, target, RELATIONS.SOURCED_FROM, quote=quote)
        self.assertEqual(self.count('()-[:SOURCED_FROM]->()'), 2)

    def test_money_endpoints_and_addresses_use_domain_vocabulary(self):
        flow = self.add('Payment', TYPES.MONEY_FLOW)
        company = self.add('Client', TYPES.COMPANY)
        service = self.add('Installation', TYPES.SERVICE)
        solution = self.add('Checklist', TYPES.SOLUTION)
        problem = self.add('Rework', TYPES.PROBLEM)
        link_node(self.conn, flow, company, RELATIONS.FROM)
        link_node(self.conn, flow, service, RELATIONS.TO)
        link_node(self.conn, solution, problem, RELATIONS.ADDRESSES)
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
        link_node(self.conn, sales, acme, RELATIONS.PART_OF)
        link_node(self.conn, field_sales, sales, RELATIONS.PART_OF)
        link_node(self.conn, john, field_sales, RELATIONS.WORKS_IN)

    def find(self, **filters):
        return [n['name'] for n in find_nodes(self.conn, **filters)]

    def test_name_and_type(self):
        nodes = find_nodes(self.conn, name='John', type=TYPES.PERSON)
        self.assertEqual([(n['name'], n.labels[0]) for n in nodes], [('John', 'person')])

    def test_name_only_returns_every_type(self):
        self.assertEqual([n.labels[0] for n in find_nodes(self.conn, name='John')], ['person', 'system'])

    def test_type_only(self):
        self.assertEqual(self.find(type=TYPES.DEPARTMENT), ['Field Sales', 'Sales'])

    def test_no_filters_returns_every_node_sorted_by_name(self):
        self.assertEqual(self.find(), ['Acme', 'Field Sales', 'John', 'John', 'Sales', 'visit-1'])

    def test_no_match_returns_empty_list(self):
        self.assertEqual(find_nodes(self.conn, name='Nobody'), [])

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
            find_nodes(self.conn, relation=RELATIONS.PART_OF)


class UpdateNodeTest(GraphTest):
    def setUp(self):
        super().setUp()
        acme = self.add('Acme', TYPES.COMPANY)
        self.john = self.add('John', TYPES.PERSON)
        self.add('John', TYPES.SYSTEM)
        self.john = find_nodes(self.conn, name='John', type=TYPES.PERSON)[0]
        link_node(self.conn, self.john, acme, RELATIONS.WORKS_IN)
        self.conn.execute("MATCH ()-[r:WORKS_IN]->() SET r.note = 'visit 1'")

    def test_sets_and_removes_properties(self):
        john = update_node(self.conn, self.john, {'name': 'Johnny', 'role': 'CFO'})
        self.assertIsInstance(john, relate.Node)
        self.assertEqual(john.properties, {**self.john.properties, 'name': 'Johnny', 'role': 'CFO'})
        john = update_node(self.conn, john, {'role': None})
        self.assertEqual(john.properties, {**self.john.properties, 'name': 'Johnny'})

    def test_type_change_moves_label_without_storing_type(self):
        john = update_node(self.conn, self.john, {'type': TYPES.PROCESS})
        self.assertEqual(john.labels, ['process'])
        self.assertNotIn('type', john.properties)
        self.assertEqual(find_nodes(self.conn, type=TYPES.PERSON), [])

    def test_invalid_type_changes_leave_node_unchanged(self):
        for changes in ({'type': 'invented', 'name': 'Johnny'}, {'type': 'source'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                update_node(self.conn, self.john, changes)
        self.assertEqual(find_nodes(self.conn, type=TYPES.PERSON)[0].properties, self.john.properties)
        with self.assertRaises(ValueError):
            update_node(self.conn, self.evidence, {'type': 'person'})

    def test_missing_node_raises_without_creating_anything(self):
        self.conn.execute('MATCH (n) WHERE elementId(n) = $id DETACH DELETE n',
                          {'id': self.john.element_id})
        before = find_nodes(self.conn)
        with self.assertRaises(ValueError):
            update_node(self.conn, self.john, {'name': 'Johnny'})
        self.assertEqual(find_nodes(self.conn), before)

    def test_changes_only_that_node_and_keeps_links(self):
        update_node(self.conn, self.john, {'name': 'Johnny'})
        self.assertEqual([n.labels[0] for n in find_nodes(self.conn, name='John')], ['system'])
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
                update_node(self.conn, self.john, changes)
            current = find_nodes(self.conn, name='John', type=TYPES.PERSON)[0]
            self.assertEqual(current.properties, self.john.properties)
            self.assertEqual(self.count('(:person)-[:WORKS_IN]->(:company)'), 1)


if __name__ == '__main__':
    unittest.main()
