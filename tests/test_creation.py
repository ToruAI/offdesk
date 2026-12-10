import unittest
from uuid import UUID

from tools.ontology.nodes import EntityNode, ProblemNode, SourceNode, ValueNode
from tools.ontology.nodes.base import RESERVED
from tools.ontology.nodes.valuation import VALUE_KEYS


SOURCE = {
    'kind': 'interview', 'body': 'First observation.',
    'date': '2026-11-14', 'provenance': 'Visit recording 1', 'consent': True,
}
VALUE = {'low': 1, 'high': 2, 'unit': 'events/year', 'basis': 'stated', 'author': 'fde-agent'}


class CreationTest(unittest.TestCase):
    def setUp(self):
        self.source = SourceNode.create('Visit', SOURCE)
        self.evidence = {'source': self.source.id, 'quote': 'First observation.'}
        self.owner = ProblemNode.create('Manual work', {}, **self.evidence)

    def test_source_and_person_creation_preserve_constructor_policies(self):
        self.assertIs(type(self.source), SourceNode)
        self.assertEqual(self.source.properties['review'], 'proposed')
        person = EntityNode.create('Ada', {'role': 'CFO', 'category': 'person'}, **self.evidence)
        self.assertIs(type(person), EntityNode)
        self.assertEqual(person.name, 'Ada')
        self.assertEqual(person.properties['role'], 'CFO')
        self.assertEqual(str(UUID(person.id)), person.id)
        self.assertEqual(EntityNode.validate_properties(person.properties), [])

        for evidence in ({}, {'source': self.source.id, 'quote': '  '}):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                EntityNode.create('Ada', {'category': 'person'}, **evidence)
        with self.assertRaisesRegex(ValueError, 'Sources cannot cite'):
            SourceNode.create('Visit', SOURCE, **self.evidence)

    def test_value_creation_requires_problem_without_changing_durable_schema(self):
        original_owner = dict(self.owner.properties)
        meta = dict(VALUE)
        for kind in VALUE_KEYS:
            with self.subTest(kind=kind):
                value = ValueNode.create(kind, meta, owner=self.owner, **self.evidence)
                self.assertIs(type(value), ValueNode)
                self.assertEqual(value.properties, {
                    **VALUE, 'kind': kind, 'id': value.id, 'name': kind,
                    'review': 'proposed', 'verdict': 'unverified',
                })
                self.assertEqual(ValueNode.validate_properties(value.properties), [])
        self.assertEqual(meta, VALUE)
        self.assertEqual(self.owner.properties, original_owner)

        properties_only = ValueNode('Frequency', {**VALUE, 'kind': 'frequency'}, **self.evidence)
        self.assertEqual(properties_only.name, 'Frequency')

    def test_value_creation_rejects_missing_or_wrong_owner_and_duplicate_kind(self):
        with self.assertRaisesRegex(ValueError, 'Value owner must be a problem'):
            ValueNode.create('frequency', VALUE, **self.evidence)
        person = EntityNode.create('Ada', {'category': 'person'}, **self.evidence)
        for owner in (None, self.source, person, self.owner.id, self.owner.properties):
            with self.subTest(owner=owner), self.assertRaisesRegex(ValueError, 'Value owner must be a problem'):
                ValueNode.create('frequency', VALUE, owner=owner, **self.evidence)
        for kind in ('frequency', 'annual_loss', None):
            meta = {**VALUE, 'kind': kind}
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, 'kind argument'):
                ValueNode.create('frequency', meta, owner=self.owner, **self.evidence)
            self.assertEqual(meta, {**VALUE, 'kind': kind})

    def test_value_author_remains_immutable_and_updates_leave_original_untouched(self):
        value = ValueNode.create('frequency', VALUE, owner=self.owner, **self.evidence)
        original = dict(value.properties)
        for author in ('another-agent', None, ''):
            with self.subTest(author=author), self.assertRaisesRegex(ValueError, 'author is immutable'):
                value.updated({'author': author, 'low': 0})
            self.assertEqual(value.properties, original)

        updated = value.updated({'author': VALUE['author'], 'low': 0})
        self.assertEqual(updated.properties['author'], VALUE['author'])
        self.assertEqual(updated.properties['low'], 0)
        self.assertEqual(updated.id, value.id)
        self.assertEqual(value.properties, original)

    def test_reserved_updates_are_rejected_without_mutating_nodes(self):
        person = EntityNode.create('Ada', {'category': 'person'}, **self.evidence)
        value = ValueNode.create('frequency', VALUE, owner=self.owner, **self.evidence)
        for node in (person, value):
            original = dict(node.properties)
            for key in RESERVED - {'name', 'type'}:
                with self.subTest(node=node.type, key=key), self.assertRaisesRegex(ValueError, 'reserved evidence fields'):
                    node.updated({key: None, 'name': 'Changed'})
                self.assertEqual(node.properties, original)
        with self.assertRaisesRegex(ValueError, 'Cannot convert source or value types'):
            value.updated({'type': person.type})
        self.assertEqual(value.properties, original)


if __name__ == '__main__':
    unittest.main()
