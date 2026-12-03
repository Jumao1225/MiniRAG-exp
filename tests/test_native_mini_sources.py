import copy
import unittest
from unittest.mock import AsyncMock, patch

from minirag.base import QueryParam
from minirag.operate import kwd2chunk, minirag_query, path2chunk


class Graph:
    async def get_node(self, name):
        return {"source_id": f"node-{name}", "description": name}

    async def get_edge(self, source, target):
        return {"source_id": f"edge-{source}-{target}"}


class NativeSourcesTests(unittest.IsolatedAsyncioTestCase):
    async def test_last_path_discards_higher_scoring_earlier_evidence(self):
        paths = {("A", "B"): [1, 1], ("A", "C"): [0, 1]}
        edges = {path: [path] for path in paths}
        result = await path2chunk(
            {"A": {"Path": copy.deepcopy(paths)}}, Graph(), edges, None, max_chunks=2
        )
        self.assertEqual(result["A"]["Path"], ["edge-A-C", "node-A"])
        fixed = await path2chunk(
            {"A": {"Path": paths}}, Graph(), edges, None, max_chunks=2,
            accumulate_path_sources=True,
        )
        self.assertEqual(fixed["A"]["Path"], ["node-A", "edge-A-B"])

    async def test_pathless_anchor_keeps_node_source_fallback(self):
        fixed = await path2chunk(
            {"A": {"Path": {}}}, Graph(), {}, None,
            accumulate_path_sources=True, include_all_edge_sources=True,
        )
        self.assertEqual(fixed["A"]["Path"], ["node-A"])

    async def test_second_voting_edge_has_no_source_candidate(self):
        path = ("A", "B", "C")
        result = await path2chunk(
            {"A": {"Path": {path: [0, 2]}}},
            Graph(), {path: [("A", "B"), ("B", "C")]}, None
        )
        self.assertEqual(result["A"]["Path"], ["edge-A-B", "node-A"])
        fixed = await path2chunk(
            {"A": {"Path": {path: [0, 2]}}},
            Graph(), {path: [("A", "B"), ("B", "C")]}, None,
            include_all_edge_sources=True,
        )
        self.assertEqual(fixed["A"]["Path"], ["edge-A-B", "edge-B-C", "node-A"])

    def test_head_bonus_leaks_to_nonmatching_tail(self):
        candidates = {
            "first": [{"Score": 1, "Path": ["head", "tail"]}],
            "second": [{"Score": 2, "Path": ["competitor"]}],
        }
        self.assertEqual(kwd2chunk(candidates, ["head"], 2), ["head", "tail"])
        self.assertEqual(
            kwd2chunk(candidates, ["head"], 2, isolate_chunk_bonus=True),
            ["head", "competitor"],
        )

    async def test_relation_provenance_reaches_serialized_sources(self):
        graph = Graph()
        graph.get_types = AsyncMock(return_value=(["TYPE"], {}))
        graph.get_neighbors_within_k_hops = AsyncMock(return_value=[("A", "B", "C")])
        graph.get_node_from_types = AsyncMock(return_value=[{"entity_name": "C"}])
        names = AsyncMock()
        names.query.return_value = [{"entity_name": "A", "distance": 1.0}]
        relations = AsyncMock()
        relations.query.return_value = [
            {"src_id": "A", "tgt_id": "B"},
            {"src_id": "B", "tgt_id": "C"},
        ]
        vectors = AsyncMock()
        vectors.query.return_value = []
        chunks = AsyncMock()
        chunks.get_by_id.side_effect = lambda cid: {"content": cid}
        model = AsyncMock(
            return_value='{"entities_from_query":["A"],"answer_type_keywords":["TYPE"]}'
        )

        async def context(**flags):
            return await minirag_query(
                "query", graph, None, names, relations, vectors, chunks, None,
                QueryParam(top_k=6, only_need_context=True, **flags),
                {"llm_model_func": model},
            )

        with patch("minirag.operate.truncate_list_by_token_size", side_effect=lambda rows, **_: rows):
            baseline = (await context()).split("-----Sources-----")[1]
            fixed = (await context(mini_include_all_edge_sources=True)).split(
                "-----Sources-----"
            )[1]
        self.assertIn("edge-A-B", baseline)
        self.assertNotIn("edge-B-C", baseline)
        self.assertIn("edge-A-B", fixed)
        self.assertIn("edge-B-C", fixed)
        self.assertEqual(model.await_count, 2)

        async def sources(source, target):
            if (source, target) == ("A", "B"):
                return {"source_id": "edge-A-B<SEP>extra-1<SEP>extra-2"}
            return await Graph().get_edge(source, target)

        graph.get_edge = sources
        with patch("minirag.operate.truncate_list_by_token_size", side_effect=lambda rows, **_: rows):
            crowded = (await context(
                mini_accumulate_path_sources=True,
                mini_include_all_edge_sources=True,
                mini_isolate_chunk_bonus=True,
            )).split("-----Sources-----")[1]
        self.assertIn("extra-2", crowded)
        self.assertNotIn("edge-B-C", crowded)


if __name__ == "__main__":
    unittest.main()
