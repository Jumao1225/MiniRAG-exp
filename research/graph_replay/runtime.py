"""Load frozen, trusted repository functions without importing MiniRAG/models."""
import ast
import __future__
import asyncio
from collections import Counter, defaultdict
import hashlib
import html
import logging
import re


def functions(text, names, env, filename):
    tree = ast.parse(text)
    selected = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    if {n.name for n in selected} != set(names):
        raise ValueError(f"Missing frozen functions in {filename}")
    for fn in selected:
        fn.returns = None
        for arg in [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]:
            arg.annotation = None
    exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])), filename, "exec", flags=__future__.annotations.compiler_flag), env)


def load_runtime(source_dir):
    # These are source snapshots created from the local repository, not dataset text.
    prompt_env = {}
    exec(compile((source_dir / 'prompt.py.txt').read_text(encoding='utf-8'), 'frozen/prompt.py', 'exec'), prompt_env)
    env = {'asyncio': asyncio, 'Counter': Counter, 'defaultdict': defaultdict,
           'html': html, 're': re, 'md5': hashlib.md5, 'logger': logging.getLogger('graph_replay'),
           'GRAPH_FIELD_SEP': prompt_env['GRAPH_FIELD_SEP'], 'PROMPTS': prompt_env['PROMPTS']}
    functions((source_dir / 'utils.py.txt').read_text(encoding='utf-8'),
              ['clean_str', 'is_float_regex', 'split_string_by_multi_markers',
               'pack_user_ass_to_openai_messages', 'compute_mdhash_id'], env, 'frozen/utils.py')
    functions((source_dir / 'operate.py.txt').read_text(encoding='utf-8'),
              ['_handle_single_entity_extraction', '_handle_single_relationship_extraction',
               '_merge_nodes_then_upsert', '_merge_edges_then_upsert', 'extract_entities'], env, 'frozen/operate.py')
    return env


class MemoryGraph:
    def __init__(self):
        self.nodes = {}
        self.edges = {}

    async def get_node(self, key):
        return self.nodes.get(key)

    async def has_node(self, key):
        return key in self.nodes

    async def upsert_node(self, key, node_data):
        self.nodes[key] = dict(node_data)

    async def has_edge(self, a, b):
        return tuple(sorted((a, b))) in self.edges

    async def get_edge(self, a, b):
        return self.edges.get(tuple(sorted((a, b))))

    async def upsert_edge(self, a, b, edge_data):
        self.edges[tuple(sorted((a, b)))] = dict(edge_data)
