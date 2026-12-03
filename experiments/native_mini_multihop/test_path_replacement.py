"""Regression tests for the opt-in native path source replacement."""
from copy import deepcopy
import unittest

from minirag.base import QueryParam
from minirag.operate import choose_path_source_replacement, path2chunk


class Graph:
    async def get_node(self, name):
        return {"source_id": {"A": "unique", "B": "missing", "C": "unique"}[name],
                "description": name}

    async def get_edge(self, a, b):
        from minirag.prompt import GRAPH_FIELD_SEP
        return {"source_id": GRAPH_FIELD_SEP.join(
            {("A", "B"): ["first", "second"], ("B", "C"): ["missing"]}[a, b]
        )}


class PathReplacementTests(unittest.IsolatedAsyncioTestCase):
    async def test_redundant_chunk_gives_way_to_second_hop_from_same_pool(self):
        self.assertFalse(QueryParam().mini_replace_redundant_path_source)
        path = ("A", "B", "C")
        paths = {"A": {"Score": 1.0, "Path": {path: [1, 2]}}}
        votes = {path: [("A", "B"), ("B", "C")]}
        observations = []

        def record(entity, scores, selected, relations, event):
            observations.append((scores, event))

        kwargs = dict(max_chunks=3, accumulate_path_sources=True, observer=record)
        before = await path2chunk(deepcopy(paths), Graph(), votes, "question", **kwargs)
        after = await path2chunk(deepcopy(paths), Graph(), votes, "question",
                                 replace_redundant_path_source=True, **kwargs)
        self.assertEqual(before["A"]["Path"], ["unique", "first", "second"])
        self.assertEqual(after["A"]["Path"], ["unique", "second", "missing"])
        self.assertEqual(observations[0][0], observations[1][0])
        self.assertEqual(observations[1][1]["missing_edge"], ("B", "C"))

    async def test_retain_chunks_that_uniquely_cover_other_relations_on_path(self):
        path = ("A", "B", "C", "D", "E")
        chosen = ["first", "second", "other"]
        paths = [{"path": path, "score": 6, "relations": [
            (("A", "B"), ["first", "second"]),
            (("B", "C"), ["first"]),
            (("C", "D"), ["second"]),
            (("D", "E"), ["missing"]),
        ]}]
        self.assertIsNone(choose_path_source_replacement(dict.fromkeys(chosen + ["missing"], 10), chosen, paths))
        self.assertEqual(chosen, ["first", "second", "other"])

    async def test_score_limit_is_inclusive_and_pool_is_fixed(self):
        chosen = ["first", "second", "other"]
        paths = [{"path": ("A", "B", "C"), "score": 4, "relations": [
            (("A", "B"), ["first", "second"]), (("B", "C"), ["missing"]),
        ]}]
        scores = dict.fromkeys(chosen, 10)
        self.assertIsNone(choose_path_source_replacement(scores, chosen, paths))
        self.assertIsNone(choose_path_source_replacement({**scores, "missing": 7}, chosen, paths))
        self.assertEqual(choose_path_source_replacement({**scores, "missing": 8}, chosen, paths)["incoming"],
                         "missing")
