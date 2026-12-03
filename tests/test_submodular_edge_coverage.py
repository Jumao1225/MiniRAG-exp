import unittest
from unittest.mock import AsyncMock, patch

from minirag.base import QueryParam
from minirag.operate import minirag_query, submodular_graph_chunk_selection


class SubmodularEdgeCoverageTests(unittest.IsolatedAsyncioTestCase):
    def test_dehub_and_submodular_decay_prefers_distinct_edges(self):
        # Edge E1 has 2 chunks (c1, c2) with score 2; Edge E2 has 1 chunk (c3) with score 2.
        # Under submodular decay (gamma=0.5), after picking c3 (covering E2) and c1 (covering E1),
        # c2's gain on E1 decays, so another uncovered edge E3 (c4) beats c2.
        anchor = {
            "Score": 1.0,
            "Path": ["node-bg"],
            "_graph_chunks": {"node-bg", "c1", "c2", "c3", "c4"},
            "_edge_stats": {
                ("A", "B"): [2, 2, ("c1", "c2")],
                ("B", "C"): [2, 2, ("c3",)],
                ("C", "D"): [2, 0, ("c4",)],
            },
        }
        selected = submodular_graph_chunk_selection(
            {"kw": [anchor]}, chunks_ids=[], chunk_nums=3, alpha_vec=5.0, alpha_edge=2.0, gamma=0.5
        )
        self.assertIn("c3", selected)
        self.assertIn("c4", selected)
        self.assertEqual(len(selected), 3)

    def test_never_injects_external_non_graph_vector_chunks(self):
        anchor = {
            "Score": 1.0,
            "Path": ["g1"],
            "_graph_chunks": {"g1", "g2"},
            "_edge_stats": {("A", "B"): [2, 0, ("g2",)]},
        }
        selected = submodular_graph_chunk_selection(
            {"kw": [anchor]},
            chunks_ids=["external-1", "g2", "external-2"],
            chunk_nums=3,
        )
        self.assertEqual(set(selected), {"g1", "g2"})
        self.assertEqual(selected[0], "g2")

    async def test_end_to_end_minirag_query_flag_recovers_second_hop_edge(self):
        class Graph:
            async def get_node(self, name):
                return {"source_id": f"node-{name}", "description": name}

            async def get_edge(self, source, target):
                if (source, target) == ("A", "B"):
                    return {"source_id": "edge-AB-1<SEP>edge-AB-2<SEP>edge-AB-3"}
                return {"source_id": f"edge-{source}-{target}"}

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
        vectors.query.return_value = [{"id": "edge-B-C"}]
        chunks = AsyncMock()
        chunks.get_by_id.side_effect = lambda cid: {"content": cid}
        model = AsyncMock(
            return_value='{"entities_from_query":["A"],"answer_type_keywords":["TYPE"]}'
        )

        with patch("minirag.operate.truncate_list_by_token_size", side_effect=lambda rows, **_: rows):
            ctx = await minirag_query(
                "query", graph, None, names, relations, vectors, chunks, None,
                QueryParam(top_k=6, only_need_context=True, mini_submodular_edge_coverage=True),
                {"llm_model_func": model},
            )
        sources_part = ctx.split("-----Sources-----")[1]
        self.assertIn("edge-B-C", sources_part)


if __name__ == "__main__":
    unittest.main()
