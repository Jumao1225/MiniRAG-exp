"""Evidence metrics tests use offline fixtures and never run retrieval or models."""
import copy
from pathlib import Path
import unittest

from evidence import evaluate_retrieval, load_queries, normalize_timestamp


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.chunks = {
            "chunk-a0": {"full_doc_id": "hash-a", "chunk_order_index": 0,
                         "content": "Time: 20260121_10:00\nmessage beginning"},
            "chunk-a1": {"full_doc_id": "hash-a", "chunk_order_index": 1,
                         "content": "continuation without its own header"},
            "chunk-b": {"full_doc_id": "hash-b", "chunk_order_index": 0,
                        "content": "Time: 20260701_10:00\nsecond message"},
        }
        self.query = {"id": "0", "question": "same question", "type": "Multi",
                      "evidence": "20260121_10:00<and>20260701_10:00"}

    def test_timestamp_variants_and_invalid_dates(self):
        for value in ["20260121_1000", " 20260121_10:00 ", "Time: 20260121_10:00",
                      "2026-01-21 10:00", "2026-01-21T10:00:00"]:
            self.assertEqual(normalize_timestamp(value), "20260121_10:00")
        for value in ["20260230_10:00", "20260121_25:00", "What", None]:
            self.assertIsNone(normalize_timestamp(value))

    def test_lihua_message_and_conservative_chunk_metrics_differ(self):
        result = evaluate_retrieval([self.query], {"0": ["chunk-a1", "chunk-b"]}, self.chunks)
        self.assertEqual(result["average_recall"], 1.0)
        self.assertEqual(result["all_evidence_success_rate"], 1.0)
        self.assertEqual(result["all_mapped_chunks_average_recall"], 2 / 3)
        self.assertEqual(result["all_mapped_chunks_success_rate"], 0.0)
        self.assertEqual(result["per_query"][0]["evidence_level"], "message")

    def test_missing_trace_is_zero_and_does_not_shrink_denominator(self):
        query2 = dict(self.query, id="1")
        result = evaluate_retrieval([self.query, query2],
                                    [{"query_id": "0", "chunk_ids": list(self.chunks)}], self.chunks)
        self.assertEqual(result["scored_count"], 2)
        self.assertEqual(result["average_recall"], 0.5)
        self.assertEqual(result["all_evidence_success_rate"], 0.5)
        self.assertEqual(result["missing_trace_count"], 1)
        self.assertEqual(result["scored_missing_trace_count"], 1)
        self.assertTrue(result["per_query"][1]["missing_trace"])

    def test_all_missing_predictions_explicitly_report_zero(self):
        result = evaluate_retrieval([self.query], [], self.chunks)
        self.assertEqual(result["average_recall"], 0)
        self.assertEqual(result["trace_row_count"], 0)
        self.assertEqual(result["missing_trace_count"], 1)

    def test_partially_unresolved_gold_excludes_entire_query(self):
        missing = dict(self.query, id="1", evidence="20260121_10:00<and>20260122_10:00")
        invalid = dict(self.query, id="2", evidence="What")
        result = evaluate_retrieval([self.query, missing, invalid],
                                    {"0": ["chunk-a0"], "1": ["chunk-a0"], "2": []}, self.chunks)
        self.assertEqual(result["scored_count"], 1)
        self.assertEqual(result["unresolved_gold_excluded_count"], 2)
        self.assertEqual(result["average_recall"], 0.5)
        self.assertIn("time:20260122_10:00", result["per_query"][1]["unresolved_gold"])
        self.assertEqual(result["per_query"][1]["status"], "unresolved_gold_excluded")

    def test_null_excluded_independent_of_answer_string(self):
        nulls = [{"id": "n1", "type": "Null", "evidence": "N/A"},
                 {"id": "n2", "type": "null_query", "evidence": [], "evidence_doc_ids": []}]
        result = evaluate_retrieval(nulls, {}, self.chunks)
        self.assertEqual(result["null_excluded_count"], 2)
        self.assertEqual(result["scored_count"], 0)
        self.assertIsNone(result["average_recall"])
        self.assertIsNone(result["all_evidence_success_rate"])

    def test_duplicate_question_text_still_counts_distinct_ids(self):
        original = {"q1": {k: v for k, v in self.query.items() if k != "id"},
                    "q2": {k: v for k, v in self.query.items() if k != "id"}}
        loaded = load_queries(original)
        self.assertEqual([q["id"] for q in loaded], ["q1", "q2"])
        result = evaluate_retrieval(loaded, {"q1": list(self.chunks), "q2": []}, self.chunks)
        self.assertEqual(result["query_count"], 2)
        self.assertEqual(result["average_recall"], 0.5)

    def test_multihop_joins_urls_to_hashed_docs_and_deduplicates_facts(self):
        chunks = {
            "c1": {"full_doc_id": "doc-hash1", "content": "url: https://news.test/a\nfirst"},
            "c2": {"full_doc_id": "doc-hash1", "content": "continuation"},
            "c3": {"full_doc_id": "doc-hash2", "content": "url: https://news.test/b\nsecond"},
        }
        query = {"id": "m", "type": "comparison_query", "evidence_doc_ids": ["doc_0001", "doc_0002"],
                 "evidence": [{"url": "https://news.test/a", "fact": "one"},
                              {"url": "https://news.test/a", "fact": "another"},
                              {"url": "https://news.test/b", "fact": "three"}]}
        result = evaluate_retrieval([query], {"m": ["c1", "c2", "c2"]}, chunks)
        self.assertEqual(result["average_recall"], 0.5)
        self.assertEqual(result["per_query"][0]["gold_unit_count"], 2)
        self.assertEqual(result["per_query"][0]["selected_chunk_count"], 2)
        both = evaluate_retrieval([query], {"m": ["c2", "c3"]}, chunks)
        self.assertEqual(both["all_evidence_success_rate"], 1)
        self.assertEqual(both["per_query"][0]["evidence_level"], "document")

    def test_multihop_direct_doc_ids_without_headers(self):
        query = {"id": "d", "type": "inference_query", "evidence_doc_ids": ["doc_0001"],
                 "evidence": [{"url": "https://news.test/a"}]}
        chunks = {"c": {"full_doc_id": "doc_0001", "content": "document body"}}
        result = evaluate_retrieval([query], {"d": ["c"]}, chunks)
        self.assertEqual(result["all_evidence_success_rate"], 1)

    def test_multi_message_document_does_not_inherit_all_headers(self):
        chunks = {"a": {"full_doc_id": "d", "content": "Time: 20260121_10:00\nfirst"},
                  "b": {"full_doc_id": "d", "content": "Time: 20260701_10:00\nsecond"}}
        result = evaluate_retrieval([self.query], {"0": ["a"]}, chunks)
        self.assertEqual(result["average_recall"], 0.5)

    def test_raw_multihop_schema(self):
        queries = load_queries([{"query": "question", "question_type": "temporal_query",
                                "evidence_list": [{"url": "https://news.test/a"}]}])
        chunks = {"c": {"full_doc_id": "hashed", "content": "url: https://news.test/a\nbody"}}
        result = evaluate_retrieval(queries, [{"id": "0", "selected_chunk_ids": ["c"]}], chunks)
        self.assertEqual(result["by_type"]["temporal_query"]["all_evidence_success_rate"], 1)

    def test_unknown_chunks_extra_rows_and_budget_diagnostics(self):
        traces = {"0": {"chunk_ids": ["unknown"], "token_budget": 10, "context_tokens": 11},
                  "unused": {"selected_chunk_ids": []}}
        result = evaluate_retrieval([self.query], traces, self.chunks)
        self.assertEqual(result["average_recall"], 0)
        self.assertEqual(result["extra_trace_ids"], ["unused"])
        self.assertEqual(result["per_query"][0]["unknown_selected_chunk_ids"], ["unknown"])
        self.assertEqual(result["budget_tokens_values"], [10])
        self.assertEqual(result["token_budget_violation_ids"], ["0"])

    def test_ambiguous_duplicate_ids_and_malformed_traces_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate query ID"):
            evaluate_retrieval([self.query, self.query], [], self.chunks)
        with self.assertRaisesRegex(ValueError, "Duplicate trace ID"):
            evaluate_retrieval([self.query], [{"id": "0", "chunk_ids": []}] * 2, self.chunks)
        with self.assertRaisesRegex(ValueError, "explicit id"):
            evaluate_retrieval([self.query], [{"chunk_ids": []}], self.chunks)
        with self.assertRaisesRegex(ValueError, "list of selected"):
            evaluate_retrieval([self.query], [{"id": "0", "chunk_ids": "chunk-a0"}], self.chunks)

    def test_pure_api_does_not_modify_inputs(self):
        traces = {"0": {"selected_chunk_ids": ["chunk-a0", "chunk-a0"]}}
        before = copy.deepcopy((self.query, traces, self.chunks))
        evaluate_retrieval([self.query], traces, self.chunks)
        self.assertEqual((self.query, traces, self.chunks), before)

    def test_repository_query_file_schemas(self):
        root = Path(__file__).resolve().parents[2]
        lihua = load_queries(root / "dataset/LiHua-World/qa/prepared_queries.json")
        original = load_queries(root / "dataset/LiHua-World/qa/query_set.json")
        multihop = load_queries(root / "dataset/MultiHop-RAG/qa/prepared_queries.json")
        self.assertEqual(len(lihua), len(original))
        self.assertEqual(lihua[0]["id"], original[0]["id"])
        self.assertTrue(multihop[0]["evidence_doc_ids"])
        self.assertTrue(multihop[0]["evidence"][0]["url"])


if __name__ == "__main__":
    unittest.main()
