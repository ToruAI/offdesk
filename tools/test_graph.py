"""Unit tests for graph.py. Run from the project root: uv run python tools/test_graph.py"""
import unittest

import relate
from graph import RELATIONS, TYPES, add_node, find_nodes, update_node


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.conn = relate.connect(':memory:')
        self.addCleanup(self.conn.close)

    def count(self, pattern):
        return self.conn.execute(f'MATCH {pattern} RETURN count(*) AS n').single()['n']


class AddNodeTest(GraphTest):
    def test_creates_node_without_link(self):
        node = add_node(self.conn, 'Acme', TYPES.COMPANY, RELATIONS.PART_OF, {})

        self.assertEqual(node['name'], 'Acme')
        self.assertEqual(node['type'], 'company')
        self.assertEqual(node.labels, ['company'])
        self.assertEqual(self.count('()-[]->()'), 0)

    def test_links_new_node_to_target_with_meta(self):
        acme = add_node(self.conn, 'Acme', TYPES.COMPANY, RELATIONS.PART_OF, {})
        ada = add_node(self.conn, 'Ada', TYPES.PERSON, RELATIONS.WORKS_IN, {'source': 'visit 1'}, target='Acme')

        link = self.conn.execute('MATCH ()-[r]->() RETURN r').single()['r']
        self.assertEqual(link.type, 'WORKS_IN')
        self.assertEqual(link.start_node, ada.id)
        self.assertEqual(link.end_node, acme.id)
        self.assertEqual(link.properties, {'source': 'visit 1'})

    def test_rejects_unknown_type_and_relation(self):
        with self.assertRaises(ValueError):
            add_node(self.conn, 'Ada', 'invented', RELATIONS.WORKS_IN, {})
        with self.assertRaises(ValueError):
            add_node(self.conn, 'Ada', TYPES.PERSON, 'invented', {})

        self.assertEqual(self.count('(n)'), 0)

    def test_missing_target_creates_nothing(self):
        with self.assertRaises(ValueError):
            add_node(self.conn, 'Ada', TYPES.PERSON, RELATIONS.WORKS_IN, {}, target='Nobody')

        self.assertEqual(self.count('(n)'), 0)

    def test_stores_quotes_in_name_verbatim(self):
        name = "O'Brien\") DETACH DELETE n //"
        add_node(self.conn, 'Acme', TYPES.COMPANY, RELATIONS.PART_OF, {})
        add_node(self.conn, name, TYPES.PERSON, RELATIONS.WORKS_IN, {}, target='Acme')

        self.assertEqual([n['name'] for n in find_nodes(self.conn, type=TYPES.PERSON)], [name])
        self.assertEqual(self.count('(n)'), 2)

    def test_same_name_and_type_reuses_node_and_adds_link(self):
        add_node(self.conn, 'Sales', TYPES.DEPARTMENT, RELATIONS.PART_OF, {})
        add_node(self.conn, 'CRM', TYPES.SYSTEM, RELATIONS.PART_OF, {})
        first = add_node(self.conn, 'John', TYPES.PERSON, RELATIONS.WORKS_IN, {}, target='Sales')
        second = add_node(self.conn, 'John', TYPES.PERSON, RELATIONS.USES, {}, target='CRM')
        add_node(self.conn, 'John', TYPES.PERSON, RELATIONS.USES, {'source': 'visit 2'}, target='CRM')

        self.assertEqual(first.element_id, second.element_id)
        self.assertEqual(self.count('(n:person)'), 1)
        self.assertEqual(self.count('()-[]->()'), 2)
        self.assertEqual(self.count("()-[:USES {source: 'visit 2'}]->()"), 1)

    def test_ambiguous_target_creates_nothing_until_target_type_given(self):
        add_node(self.conn, 'John', TYPES.PERSON, RELATIONS.PART_OF, {})
        add_node(self.conn, 'John', TYPES.SYSTEM, RELATIONS.PART_OF, {})
        with self.assertRaises(ValueError):
            add_node(self.conn, 'Laptop', TYPES.SYSTEM, RELATIONS.USES, {}, target='John')
        self.assertEqual(self.count('(n)'), 2)

        add_node(self.conn, 'Laptop', TYPES.SYSTEM, RELATIONS.PART_OF, {}, target='John', target_type=TYPES.SYSTEM)
        link = self.conn.execute('MATCH ()-[r]->(t) RETURN t.type AS type').single()
        self.assertEqual(link['type'], 'system')


class FindNodesTest(GraphTest):
    """Graph: John -WORKS_IN-> Field Sales -PART_OF-> Sales -PART_OF-> Acme, plus a system also named John."""

    def setUp(self):
        super().setUp()
        add_node(self.conn, 'Acme', TYPES.COMPANY, RELATIONS.PART_OF, {})
        add_node(self.conn, 'Sales', TYPES.DEPARTMENT, RELATIONS.PART_OF, {}, target='Acme')
        add_node(self.conn, 'Field Sales', TYPES.DEPARTMENT, RELATIONS.PART_OF, {}, target='Sales')
        add_node(self.conn, 'John', TYPES.PERSON, RELATIONS.WORKS_IN, {}, target='Field Sales')
        add_node(self.conn, 'John', TYPES.SYSTEM, RELATIONS.PART_OF, {})

    def find(self, **filters):
        return [n['name'] for n in find_nodes(self.conn, **filters)]

    def test_name_and_type(self):
        nodes = find_nodes(self.conn, name='John', type=TYPES.PERSON)

        self.assertEqual([(n['name'], n['type']) for n in nodes], [('John', 'person')])

    def test_name_only_returns_every_type(self):
        nodes = find_nodes(self.conn, name='John')

        self.assertEqual(sorted(n['type'] for n in nodes), ['person', 'system'])

    def test_type_only(self):
        self.assertEqual(self.find(type=TYPES.DEPARTMENT), ['Field Sales', 'Sales'])

    def test_no_filters_returns_every_node_sorted_by_name(self):
        self.assertEqual(self.find(), ['Acme', 'Field Sales', 'John', 'John', 'Sales'])

    def test_no_match_returns_empty_list(self):
        self.assertEqual(find_nodes(self.conn, name='Nobody'), [])

    def test_related_to_follows_any_relation_over_many_hops(self):
        self.assertEqual(self.find(related_to='Acme'), ['Field Sales', 'John', 'Sales'])

    def test_relation_must_match_every_hop(self):
        # John is excluded: his first hop is WORKS_IN.
        self.assertEqual(self.find(related_to='Acme', relation=RELATIONS.PART_OF), ['Field Sales', 'Sales'])

    def test_related_to_combines_with_type(self):
        self.assertEqual(self.find(related_to='Acme', type=TYPES.PERSON), ['John'])

    def test_links_are_followed_forward_only(self):
        # Nobody points to John, even though John points to Field Sales.
        self.assertEqual(self.find(related_to='John'), [])

    def test_cycle_returns_each_node_once(self):
        self.conn.execute("MATCH (a {name: 'Acme'}), (f {name: 'Field Sales'}) CREATE (a)-[:FEEDS]->(f)")

        self.assertEqual(self.find(related_to='Acme'), ['Acme', 'Field Sales', 'John', 'Sales'])

    def test_relation_without_related_to_raises(self):
        with self.assertRaises(ValueError):
            find_nodes(self.conn, relation=RELATIONS.PART_OF)


class UpdateNodeTest(GraphTest):
    """Graph: John (person) -WORKS_IN-> Acme, plus a system also named John."""

    def setUp(self):
        super().setUp()
        add_node(self.conn, 'Acme', TYPES.COMPANY, RELATIONS.PART_OF, {})
        self.john = add_node(self.conn, 'John', TYPES.PERSON, RELATIONS.WORKS_IN, {'source': 'visit 1'}, target='Acme')
        add_node(self.conn, 'John', TYPES.SYSTEM, RELATIONS.PART_OF, {})

    def test_sets_and_removes_properties(self):
        john = update_node(self.conn, self.john, {'name': 'Johnny', 'role': 'CFO'})
        self.assertEqual(john.properties, {'name': 'Johnny', 'role': 'CFO', 'type': 'person'})

        john = update_node(self.conn, john, {'role': None})
        self.assertEqual(john.properties, {'name': 'Johnny', 'type': 'person'})

    def test_type_change_moves_label(self):
        john = update_node(self.conn, self.john, {'type': TYPES.PROCESS})

        self.assertEqual(john['type'], 'process')
        self.assertEqual(john.labels, ['process'])

    def test_rejects_unknown_type_and_changes_nothing(self):
        with self.assertRaises(ValueError):
            update_node(self.conn, self.john, {'type': 'invented', 'name': 'Johnny'})

        self.assertEqual(find_nodes(self.conn, name='Johnny'), [])

    def test_changes_only_that_node_and_keeps_its_links(self):
        update_node(self.conn, self.john, {'name': 'Johnny'})

        self.assertEqual([n['type'] for n in find_nodes(self.conn, name='John')], ['system'])
        link = self.conn.execute('MATCH (a)-[r]->(b) RETURN a.name AS a, r.source AS source, b.name AS b').single()
        self.assertEqual((link['a'], link['source'], link['b']), ('Johnny', 'visit 1', 'Acme'))

    def test_rejects_change_that_duplicates_another_node(self):
        with self.assertRaises(ValueError):
            update_node(self.conn, self.john, {'type': TYPES.SYSTEM})

        self.assertEqual(sorted(n['type'] for n in find_nodes(self.conn, name='John')), ['person', 'system'])


if __name__ == '__main__':
    unittest.main()
