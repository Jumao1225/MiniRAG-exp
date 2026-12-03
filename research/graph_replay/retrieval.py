"""Offline adapters for comparing frozen MiniRAG evidence selection.

No MiniRAG package, model, vector store, or provider is imported here.  The
original function is extracted from trusted source snapshots.  The repaired
function retains path votes and chunk budgets, but fixes evidence accumulation
and uses explicit description/source records when they are available.
"""
import ast
import asyncio
from collections import Counter
import copy
import json
from pathlib import Path
import re

try:
    from .runtime import functions
except ImportError:
    from runtime import functions


GRAPH_FIELD_SEP = '<SEP>'


def edit_distance(left, right):
    """Unit-cost token Levenshtein distance (the original default metric)."""
    previous = list(range(len(right) + 1))
    for i, item in enumerate(left, 1):
        current = [i]
        for j, other in enumerate(right, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (item != other)))
        previous = current
    return previous[-1]


def calculate_similarity(sentences, target, k=1):
    """Match MiniRAG's default token similarity, with defined empty input."""
    target_tokens = target.lower().split()
    scores = []
    for index, sentence in enumerate(sentences):
        sentence_tokens = sentence.lower().split()
        denominator = max(len(target_tokens), len(sentence_tokens))
        score = (1 - edit_distance(target_tokens, sentence_tokens) / denominator
                 if denominator else 1.0)
        scores.append((index, score))
    scores.sort(key=lambda item: item[1], reverse=True)
    return [index for index, _ in scores[:k]]


def _source_text(source_dir, filename):
    root = Path(source_dir)
    frozen = root / (filename + '.txt')
    return (frozen if frozen.is_file() else root / filename).read_text(encoding='utf-8-sig')


def load_original_path2chunk(source_dir):
    """Return the untouched async path2chunk from a trusted source snapshot.

    ``source_dir`` is a run's ``source`` directory (or a repository MiniRAG
    source directory).  Only named function AST nodes and the separator literal
    are loaded; top-level imports and model initialization never execute.
    The callable's ``runtime`` attribute exposes the same frozen scoring helpers.
    """
    prompt_tree = ast.parse(_source_text(source_dir, 'prompt.py'))
    separator = None
    for statement in prompt_tree.body:
        if isinstance(statement, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'GRAPH_FIELD_SEP'
                for target in statement.targets):
            separator = ast.literal_eval(statement.value)
            break
    if not isinstance(separator, str) or not separator:
        raise ValueError('Frozen prompt has no valid GRAPH_FIELD_SEP literal.')
    env = {'asyncio': asyncio, 'Counter': Counter, 'copy': copy, 're': re,
           'edit_distance': edit_distance, 'GRAPH_FIELD_SEP': separator}
    functions(_source_text(source_dir, 'utils.py'),
              ['split_string_by_multi_markers', 'calculate_similarity',
               'is_continuous_subsequence', 'merge_tuples',
               'count_elements_in_tuple', 'cal_path_score_list', 'edge_vote_path'],
              env, 'frozen/utils.py')
    functions(_source_text(source_dir, 'operate.py'),
              ['path2chunk', 'scorednode2chunk', 'kwd2chunk'], env, 'frozen/operate.py')
    original = env['path2chunk']
    original.runtime = env
    return original


def _split(value):
    return [part.strip() for part in (value or '').split(GRAPH_FIELD_SEP) if part.strip()]


def _unique(values):
    return list(dict.fromkeys(values))


def _sources(row):
    """One vote per source within an edge, independent of gleaning duplicates."""
    if not row:
        return []
    records = row.get('records')
    if records:
        return _unique(source for record in records for source in _split(record.get('source_id')))
    return _unique(_split(row.get('source_id')))


def _node_sources(row, query):
    if not row:
        return []
    records = row.get('records')
    if records:
        # Rank sources by their BEST associated description.  Duplicated gleaning
        # records never add votes or change the >5 unique-source pruning budget.
        # Association always comes from the SAME explicit record, never position
        # in separately deduplicated fields; assertion IDs are not evidence IDs.
        sources = _unique(source for record in records for source in _split(record.get('source_id')))
        if query is not None and len(sources) > 5:
            indices = calculate_similarity([r.get('description', '') for r in records],
                                           query, k=len(records))
            ranked_sources = _unique(source for index in indices
                                     for source in _split(records[index].get('source_id')))
            return ranked_sources[:max(5, len(sources) // 2)]
        return sources
    # A merged legacy node does not retain the pairing.  All sources are valid
    # candidate provenance; positional association cannot be safely reconstructed.
    return _unique(_split(row.get('source_id')))


async def path2chunk_fixed(scored_paths, graph, pairs_append, query, max_chunks=3):
    """Repair provenance selection without changing path voting or final budget.

    Like the frozen original this mutates each entry's ``Path`` mapping into a
    list of chunk IDs and returns ``scored_paths``.  Missing/empty nodes produce
    no evidence.  Legacy nodes without explicit records retain all sources;
    query-based pruning is possible only when description/source pairing exists.
    """
    if max_chunks < 0:
        raise ValueError('max_chunks must be nonnegative.')
    cached_nodes = {}

    async def node_sources(node_id, filter_query):
        cache_key = (node_id, filter_query)
        if cache_key not in cached_nodes:
            row = await graph.get_node(node_id)
            cached_nodes[cache_key] = _node_sources(row, filter_query)
        return cached_nodes[cache_key]

    for entity, entry in scored_paths.items():
        totals = Counter()
        paths = entry.get('Path') or {}
        if not isinstance(paths, dict):
            raise ValueError('Expected scored path mapping before chunk selection.')
        for path, scores in paths.items():
            if not path:
                continue
            sources = []
            for a, b in pairs_append.get(path, []):
                sources.extend(_sources(await graph.get_edge(a, b)))
            sources.extend(await node_sources(path[0], None))
            if query is not None:
                for node_id in path[1:]:
                    sources.extend(await node_sources(node_id, query))
            weight = scores[0] + scores[1] + 1
            totals.update({source: count * weight for source, count in Counter(sources).items()})
        if not paths:
            totals.update(await node_sources(entity, None))
        entry['Path'] = [source for source, _ in totals.most_common(max_chunks)]
    return scored_paths


class ReplayGraph:
    """Minimal read-only graph interface, preserving JSON insertion order.

    Undirected baseline/paired exports are supported.  Assertion multigraphs need
    their own retrieval policy and are rejected rather than silently collapsed.
    For two-hop paths, leaf paths remain one hop exactly as in NetworkXStorage.
    """
    def __init__(self, graph_json):
        if isinstance(graph_json, (str, Path)):
            graph_json = json.loads(Path(graph_json).read_text(encoding='utf-8-sig'))
        if graph_json.get('directed') or graph_json.get('multigraph'):
            raise ValueError('ReplayGraph expects an undirected, non-multigraph export.')
        self.nodes = copy.deepcopy(graph_json.get('nodes', {}))
        self.edges = {}
        self._neighbors = {name: [] for name in self.nodes}
        raw_edges = graph_json.get('edges', [])
        if isinstance(raw_edges, dict):
            iterable = [dict(row, src_id=pair[0], tgt_id=pair[1])
                        for pair, row in raw_edges.items()]
        else:
            iterable = raw_edges
        for row in iterable:
            a, b = row['src_id'], row['tgt_id']
            key = tuple(sorted((a, b)))
            if key in self.edges:
                raise ValueError('Duplicate endpoint pair in simple graph export.')
            self.edges[key] = {k: copy.deepcopy(v) for k, v in row.items()
                               if k not in ('src_id', 'tgt_id')}
            for node in (a, b):
                self.nodes.setdefault(node, {})
                self._neighbors.setdefault(node, [])
            self._neighbors[a].append(b)
            if a != b:
                self._neighbors[b].append(a)

    async def get_node(self, key):
        return self.nodes.get(key)

    async def get_edge(self, a, b):
        return self.edges.get(tuple(sorted((a, b))))

    async def has_node(self, key):
        return key in self.nodes

    async def has_edge(self, a, b):
        return tuple(sorted((a, b))) in self.edges

    async def get_node_edges(self, key):
        if key not in self.nodes:
            return None
        return [(key, other) for other in self._neighbors[key]]

    async def get_neighbors_within_k_hops(self, key, k):
        if key not in self.nodes:
            return []
        if k < 1:
            raise ValueError('Hop count must be positive.')
        paths = [(key, other) for other in self._neighbors[key]]
        for _ in range(1, k):
            extended = []
            for path in paths:
                if path[-1] in path[:-1]:
                    extended.append(path)
                    continue
                additions = []
                for other in self._neighbors[path[-1]]:
                    if any((path[i], path[i + 1]) in ((path[-1], other), (other, path[-1]))
                           for i in range(len(path) - 1)):
                        continue
                    additions.append(path + (other,))
                extended.extend(additions or [path])
            paths = extended
        return paths

    async def get_types(self):
        # Keep stable first-seen order instead of set iteration.
        values = list(dict.fromkeys(row['entity_type'] for row in self.nodes.values()
                                    if 'entity_type' in row))
        return list(dict.fromkeys(value.lower() for value in values)), values

    async def get_node_from_types(self, type_list):
        return [{**row, 'entity_name': name} for name, row in self.nodes.items()
                if row.get('entity_type', '').strip('"') in type_list]

    async def node_degree(self, key):
        return len(self._neighbors.get(key, [])) + int((key, key) in self.edges)

    async def edge_degree(self, a, b):
        return await self.node_degree(a) + await self.node_degree(b)
