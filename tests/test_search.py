"""Run the search index contract: uv run python -m unittest tests.test_search."""
import re
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import search
from tools.ontology.context import AgentContext
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph

BODY = 'Rozmowa o magazynie i dostawach towaru. ' * 4 + 'Pacjenci kupują mniej recept niż rok temu.'


class WordEmbedder:
    """Deterministic stand-in for the model: texts sharing words get similar vectors."""

    def __init__(self):
        self.embedded = []

    def passages(self, text):
        words = [match.span() for match in re.finditer(r'\S+', text)]
        return [(words[first][0], words[min(first + 6, len(words)) - 1][1])
                for first in range(0, len(words), 4)]

    def embed(self, texts):
        self.embedded.extend(texts)
        vectors = []
        for text in texts:
            vector = [0.0] * search.DIMENSIONS
            for word in re.findall(r'\w+', text.lower()):
                vector[zlib.crc32(word.encode()) % search.DIMENSIONS] += 1.0
            vectors.append(vector)
        return vectors


class SearchIndexTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.client = Path(directory.name)
        with Graph(self.client / 'graph') as graph:
            self.source = graph.add_node('Wywiad z kierowniczką', TYPES.SOURCE, {
                'kind': 'interview', 'body': BODY, 'date': '2026-11-14',
                'provenance': 'Przykład testowy', 'consent': True}).id
            self.problem = graph.add_node(
                'Spadek liczby nowych klientów', TYPES.PROBLEM, {'baseline': 'rok 2025'},
                source=self.source, quote='Pacjenci kupują mniej recept').id
        self.embedder = WordEmbedder()

    def find(self, query):
        return search.search(self.client, self.embedder, query)

    def test_nodes_and_exact_source_passages_are_ranked_separately(self):
        search.sync(self.client, self.embedder)
        self.assertEqual(self.find('nowych klientów')['nodes'][0]['id'], self.problem)
        found = self.find('kupują mniej recept')
        best = found['passages'][0]
        self.assertEqual(best['id'], self.source)
        self.assertIn('kupują mniej recept', BODY[best['start']:best['end']])
        # A source with many matching passages cannot push the node out of the result.
        self.assertGreater(len(found['passages']), 1)
        self.assertEqual([node['id'] for node in found['nodes']], [self.problem])

    def test_refresh_embeds_only_changes_and_forgets_removed_text(self):
        search.sync(self.client, self.embedder)
        self.embedder.embedded.clear()
        self.assertEqual(search.sync(self.client, self.embedder),
                         {'nodes': 2, 'embedded': 0, 'deleted': 0})
        self.assertEqual(self.embedder.embedded, [])

        with Graph(self.client / 'graph') as graph:
            graph.update_node(self.problem, {'name': 'Kolejki przy okienku'})
        self.assertEqual(search.sync(self.client, self.embedder),
                         {'nodes': 2, 'embedded': 1, 'deleted': 0})
        self.assertEqual(self.find('kolejki przy okienku')['nodes'][0]['id'], self.problem)
        # 0.5 is orthogonal: the old name no longer matches anything.
        self.assertLessEqual(self.find('nowych klientów')['nodes'][0]['score'], 0.5)

        with Graph(self.client / 'graph') as graph:
            graph.query('MATCH (n:FdeNode {id: $id}) DETACH DELETE n', {'id': self.problem})
        self.assertEqual(search.sync(self.client, self.embedder),
                         {'nodes': 1, 'embedded': 0, 'deleted': 1})
        found = self.find('kolejki przy okienku')
        self.assertEqual(found['nodes'], [])
        self.assertEqual({passage['id'] for passage in found['passages']}, {self.source})

    def test_missing_index_or_graph_is_reported_not_created(self):
        with self.assertRaises(search.SearchUnavailable):
            self.find('recepty')
        with TemporaryDirectory() as empty, self.assertRaises(ValueError):
            search.sync(Path(empty), self.embedder)
        self.assertFalse((self.client / '.search').exists())

    def test_question_reaches_the_problem_only_once_an_index_exists(self):
        def loads_no_model():
            raise AssertionError('no index, so the model must not load')
        question = 'kto kupuje mniej recept'  # these words occur in the source, the whole question nowhere
        with Graph(self.client / 'graph', read_only=True) as graph:
            before = AgentContext(graph, semantic=search.searcher(self.client, loads_no_model)
                                  ).get_context(query=question)
        self.assertEqual(before['coverage']['semantic']['status'], 'unavailable')
        self.assertEqual(before['coverage']['seed_ids'], [])

        search.sync(self.client, self.embedder)
        with Graph(self.client / 'graph', read_only=True) as graph:
            after = AgentContext(graph, semantic=search.searcher(self.client, lambda: self.embedder)
                                 ).get_context(query=question)
        self.assertEqual(after['coverage']['semantic']['status'], 'ok')
        self.assertEqual({node['id'] for node in after['nodes']}, {self.problem})
        self.assertEqual(set(after['coverage']['seed_ids']), {self.problem, self.source})

    def test_passage_hit_seeds_only_nodes_quoting_it_and_starts_the_excerpt_there(self):
        filler = 'Rozmowa o magazynie i dostawach towaru. ' * 150
        body = 'Kolejka do okienka trwa godzinę. ' + filler + 'Pacjenci kupują mniej recept niż rok temu.'
        start = len(body) - 200
        with Graph(self.client / 'graph') as graph:
            source = graph.add_node('Długa notatka', TYPES.SOURCE, {
                'kind': 'fde_note', 'body': body, 'date': '2026-11-14', 'provenance': 'Przykład testowy'}).id
            inside = graph.add_node('Mniej recept', TYPES.PROBLEM, {},
                                    source=source, quote='Pacjenci kupują mniej recept').id
            graph.add_node('Kolejki', TYPES.PROBLEM, {}, source=source, quote='Kolejka do okienka')
        hits = {'status': 'ok', 'nodes': [],
                'passages': [{'id': source, 'start': start, 'end': len(body), 'score': 0.9},
                             {'id': source, 'start': len(body) + 5, 'end': len(body) + 9, 'score': 0.8}]}
        with Graph(self.client / 'graph', read_only=True) as graph:
            page = AgentContext(graph, semantic=lambda query: hits).get_context(query='pytanie bez dopasowania')
        self.assertEqual({node['id'] for node in page['nodes']}, {inside})
        self.assertEqual(set(page['coverage']['seed_ids']), {inside, source})
        excerpt = page['sources'][0]
        self.assertEqual(excerpt['offset'], start)
        self.assertIn('kupują mniej recept', excerpt['body'])


if __name__ == '__main__':
    unittest.main()
