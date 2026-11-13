"""Unit tests for graph.py. Run from the project root: uv run python tools/test_graph.py"""
import unittest

import relate
from graph import RELATIONS, TYPES, add_node, find_nodes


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
        with self.assertRaises(relate.Error):
            add_node(self.conn, 'Ada', TYPES.PERSON, RELATIONS.WORKS_IN, {}, target='Nobody')

        self.assertEqual(self.count('(n)'), 0)

    def test_stores_quotes_in_name_verbatim(self):
        name = "O'Brien\") DETACH DELETE n //"
        add_node(self.conn, 'Acme', TYPES.COMPANY, RELATIONS.PART_OF, {})
        add_node(self.conn, name, TYPES.PERSON, RELATIONS.WORKS_IN, {}, target='Acme')

        self.assertEqual([n['name'] for n in find_nodes(self.conn, type=TYPES.PERSON)], [name])
        self.assertEqual(self.count('(n)'), 2)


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


if __name__ == '__main__':
    unittest.main()
