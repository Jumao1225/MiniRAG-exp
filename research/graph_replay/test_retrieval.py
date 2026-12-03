"""Offline regression cases for original versus repaired evidence selection."""
import asyncio
import copy
from pathlib import Path
import unittest

try:
    from .retrieval import (ReplayGraph, calculate_similarity, edit_distance,
                            load_original_path2chunk, path2chunk_fixed)
    from .runtime import MemoryGraph
except ImportError:
    from retrieval import (ReplayGraph, calculate_similarity, edit_distance,
                           load_original_path2chunk, path2chunk_fixed)
    from runtime import MemoryGraph


SOURCE = Path(__file__).resolve().parents[2] / 'minirag'


def node(sources='', description='description', **extra):
    return {'source_id': sources, 'description': description, 'entity_type': 'person', **extra}


def run(function, paths, graph, pairs=None, query=None, max_chunks=3):
    return asyncio.run(function(copy.deepcopy(paths), graph, pairs or {}, query,
                                max_chunks=max_chunks))


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = staticmethod(load_original_path2chunk(SOURCE))

    def test_frozen_function_loads_with_no_model_package(self):
        self.assertEqual(self.original.__name__, 'path2chunk')
        self.assertNotIn('MiniRAG', self.original.runtime)
        self.assertNotIn('torch', self.original.runtime)
        self.assertEqual(self.original.runtime['GRAPH_FIELD_SEP'], '<SEP>')
        self.assertEqual(self.original.runtime['calculate_similarity'](
            ['irrelevant example', 'target words', 'target'], 'target words', k=2), [1, 2])

    def test_default_similarity_matches_original_and_handles_empty(self):
        sentences = ['coffee dinner', 'delivery on Monday', 'coffee', '']
        for query in ['coffee', 'delivery Monday', 'other example']:
            self.assertEqual(calculate_similarity(sentences, query, k=4),
                             self.original.runtime['calculate_similarity'](sentences, query, k=4))
        self.assertEqual(calculate_similarity(['', 'anything'], '', k=2), [0, 1])
        self.assertEqual(edit_distance(['a', 'b'], ['a', 'c', 'd']), 2)

    def test_all_edge_sources_survive(self):
        graph = MemoryGraph()
        graph.nodes = {'S': node(), 'T': node()}
        graph.edges = {('A', 'S'): node('chunk-first'), ('B', 'S'): node('chunk-second')}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 2]}}}
        pairs = {('S', 'T'): [('S', 'A'), ('S', 'B')]}
        self.assertEqual(run(self.original, paths, graph, pairs)['S']['Path'], ['chunk-first'])
        self.assertEqual(run(path2chunk_fixed, paths, graph, pairs)['S']['Path'],
                         ['chunk-first', 'chunk-second'])

    def test_accumulated_paths_not_only_last_path(self):
        graph = MemoryGraph()
        graph.nodes = {'S': node('chunk-start'), 'A': node(), 'B': node()}
        graph.edges = {('A', 'S'): node('chunk-first'), ('B', 'S'): node('chunk-second')}
        paths = {'S': {'Score': .8, 'Path': {('S', 'A'): [8, 1], ('S', 'B'): [0, 1]}}}
        pairs = {('S', 'A'): [('S', 'A')], ('S', 'B'): [('S', 'B')]}
        self.assertNotIn('chunk-first', run(self.original, paths, graph, pairs)['S']['Path'])
        self.assertEqual(set(run(path2chunk_fixed, paths, graph, pairs)['S']['Path']),
                         {'chunk-first', 'chunk-second', 'chunk-start'})

    def test_distinct_nodes_with_same_description_do_not_share_cache(self):
        graph = MemoryGraph()
        graph.nodes = {'R1': node(), 'R2': node(), 'A': node('chunk-a', 'shared'),
                       'B': node('chunk-b', 'shared')}
        paths = {'R1': {'Score': 1, 'Path': {('R1', 'A'): [0, 0]}},
                 'R2': {'Score': 1, 'Path': {('R2', 'B'): [0, 0]}}}
        original = run(self.original, paths, graph, query='shared')
        repaired = run(path2chunk_fixed, paths, graph, query='shared')
        self.assertEqual(original['R1']['Path'], ['chunk-a'])
        self.assertEqual(original['R2']['Path'], [])
        self.assertEqual(repaired['R2']['Path'], ['chunk-b'])

    def test_explicit_pairs_win_over_misaligned_merged_fields_and_duplicates(self):
        graph = MemoryGraph()
        records = [{'description': 'the exact target event', 'source_id': 'chunk-target',
                    'record_id': 'record-target'}]
        records.extend({'description': 'repeated unrelated meeting',
                        'source_id': f'chunk-other-{i}', 'record_id': f'record-{i}'}
                       for i in range(11))
        graph.nodes = {'S': node(), 'T': node(
            '<SEP>'.join([f'chunk-other-{i}' for i in range(11)] + ['chunk-target']),
            '<SEP>'.join(r['description'] for r in records), records=records)}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 0]}}}
        before = copy.deepcopy(graph.nodes)
        original = run(self.original, paths, graph, query='the exact target event', max_chunks=6)
        repaired = run(path2chunk_fixed, paths, graph, query='the exact target event', max_chunks=6)
        self.assertNotIn('chunk-target', original['S']['Path'])
        self.assertEqual(repaired['S']['Path'][0], 'chunk-target')
        self.assertEqual(len(repaired['S']['Path']), 6)
        self.assertTrue(all(value.startswith('chunk-') for value in repaired['S']['Path']))
        self.assertEqual(graph.nodes, before)

    def test_legacy_sources_not_reassociated_by_position(self):
        graph = MemoryGraph()
        graph.nodes = {'S': node(), 'T': node('chunk-a<SEP>chunk-b', 'one description')}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 0]}}}
        self.assertEqual(run(path2chunk_fixed, paths, graph, query='other')['S']['Path'],
                         ['chunk-a', 'chunk-b'])

    def test_repeated_records_do_not_change_source_votes(self):
        graph = MemoryGraph()
        start_records = [{'description': 'same', 'source_id': 'chunk-a'} for _ in range(8)]
        start_records.append({'description': 'other', 'source_id': 'chunk-b'})
        graph.nodes = {'S': node('chunk-a<SEP>chunk-b', records=start_records), 'T': node()}
        graph.edges = {('S', 'T'): node('chunk-b', records=[
            {'description': 'edge', 'source_id': 'chunk-b'} for _ in range(10)])}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 1]}}}
        pairs = {('S', 'T'): [('S', 'T')]}
        # B must keep original per-node/per-edge set semantics: b gets an edge
        # vote plus a node vote; a gets one node vote, despite eight raw records.
        self.assertEqual(run(path2chunk_fixed, paths, graph, pairs, max_chunks=1)['S']['Path'],
                         ['chunk-b'])
        self.assertEqual(run(self.original, paths, graph, pairs, max_chunks=1)['S']['Path'],
                         ['chunk-b'])

    def test_repeated_records_do_not_trigger_unique_source_pruning(self):
        graph = MemoryGraph()
        records = [{'description': 'irrelevant', 'source_id': 'chunk-a'} for _ in range(12)]
        records.extend({'description': f'other-{i}', 'source_id': f'chunk-{i}'} for i in range(4))
        graph.nodes = {'S': node(), 'T': node(records=records)}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 0]}}}
        self.assertEqual(set(run(path2chunk_fixed, paths, graph, query='query', max_chunks=5)['S']['Path']),
                         {'chunk-a', 'chunk-0', 'chunk-1', 'chunk-2', 'chunk-3'})

    def test_source_uses_best_description_without_inflated_budget(self):
        graph = MemoryGraph()
        records = [{'description': 'unrelated', 'source_id': 'chunk-target'} for _ in range(20)]
        records.append({'description': 'exact target event', 'source_id': 'chunk-target'})
        records.extend({'description': 'unrelated', 'source_id': f'chunk-{i}'} for i in range(9))
        graph.nodes = {'S': node(), 'T': node(records=records)}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 0]}}}
        selected = run(path2chunk_fixed, paths, graph, query='exact target event', max_chunks=20)['S']['Path']
        self.assertEqual(selected[0], 'chunk-target')
        self.assertEqual(len(selected), 5)  # ten unique sources, not thirty records

    def test_separate_node_edge_contributions_still_count(self):
        graph = MemoryGraph()
        graph.nodes = {'S': node('chunk-shared'), 'T': node('chunk-shared')}
        graph.edges = {('S', 'T'): node('chunk-edge', records=[
            {'description': 'edge', 'source_id': 'chunk-edge'} for _ in range(8)])}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 1]}}}
        pairs = {('S', 'T'): [('S', 'T')]}
        # shared contributes from two different nodes, edge only once.
        self.assertEqual(run(path2chunk_fixed, paths, graph, pairs, query='q', max_chunks=1)['S']['Path'],
                         ['chunk-shared'])

    def test_no_query_retains_original_descendant_policy(self):
        graph = MemoryGraph()
        graph.nodes = {'S': node('chunk-start'), 'T': node('chunk-neighbor')}
        paths = {'S': {'Score': 1, 'Path': {('S', 'T'): [0, 0]}}}
        self.assertEqual(run(path2chunk_fixed, paths, graph)['S']['Path'], ['chunk-start'])
        self.assertEqual(run(self.original, paths, graph)['S']['Path'], ['chunk-start'])

    def test_empty_paths_missing_nodes_and_budget(self):
        graph = MemoryGraph()
        graph.nodes = {'isolated': node('chunk-a<SEP>chunk-b'), 'empty': node()}
        paths = {name: {'Score': 1, 'Path': {}} for name in ['isolated', 'empty', 'missing']}
        repaired = run(path2chunk_fixed, paths, graph)
        self.assertEqual(repaired['isolated']['Path'], ['chunk-a', 'chunk-b'])
        self.assertEqual(repaired['empty']['Path'], [])
        self.assertEqual(repaired['missing']['Path'], [])
        self.assertEqual(run(path2chunk_fixed, {}, graph), {})
        self.assertEqual(run(path2chunk_fixed, paths, graph, max_chunks=0)['isolated']['Path'], [])
        with self.assertRaises(ValueError):
            run(path2chunk_fixed, paths, graph, max_chunks=-1)

    def test_empty_path_tuple_and_missing_edge_are_safe(self):
        graph = MemoryGraph()
        graph.nodes = {'S': node('chunk-s')}
        paths = {'S': {'Score': 1, 'Path': {(): [0, 0], ('S', 'missing'): [0, 1]}}}
        self.assertEqual(run(path2chunk_fixed, paths, graph,
                             {('S', 'missing'): [('S', 'missing')]}, query='query')['S']['Path'],
                         ['chunk-s'])

    def test_graph_adapter_preserves_neighbor_order_and_leaf_paths(self):
        graph = ReplayGraph({'nodes': {'S': node(), 'C': node(), 'A': node(), 'B': node()},
                             'edges': [{'src_id': 'S', 'tgt_id': 'C', **node('chunk-c')},
                                       {'src_id': 'S', 'tgt_id': 'A', **node('chunk-a')},
                                       {'src_id': 'A', 'tgt_id': 'B', **node('chunk-b')}]})
        self.assertEqual(asyncio.run(graph.get_neighbors_within_k_hops('S', 2)),
                         [('S', 'C'), ('S', 'A', 'B')])
        self.assertEqual(asyncio.run(graph.get_node_edges('S')), [('S', 'C'), ('S', 'A')])
        self.assertEqual(asyncio.run(graph.get_edge('C', 'S'))['source_id'], 'chunk-c')
        self.assertEqual(asyncio.run(graph.get_neighbors_within_k_hops('absent', 2)), [])
        self.assertEqual(asyncio.run(graph.get_types()), (['person'], ['person']))
        self.assertEqual([r['entity_name'] for r in asyncio.run(graph.get_node_from_types(['person']))],
                         ['S', 'C', 'A', 'B'])
        with self.assertRaises(ValueError):
            ReplayGraph({'directed': True, 'nodes': {}, 'edges': []})


if __name__ == '__main__':
    unittest.main()
