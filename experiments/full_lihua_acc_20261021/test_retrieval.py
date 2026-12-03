"""Read-only legacy replay checks; outputs isolated in a temporary directory."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import retrieval


class CachedReplay(unittest.TestCase):
    def test_empty_candidates_keep_question_and_do_not_load_models(self):
        query = dict(id='100', question='An empty-candidate local test?', type='Null')
        candidate = dict(id='100', question=query['question'], entities_from_query=[], answer_type_keywords=[],
            entity_results={}, relationship_results=[], chunk_results=[])
        with tempfile.TemporaryDirectory(prefix='full_acc_empty_') as folder:
            run = Path(folder)
            (run / 'queries.json').write_text(json.dumps([query]), encoding='utf-8')
            (run / 'parsing').mkdir()
            (run / 'parsing/100.json').write_text(json.dumps(dict(status='returned', question=query['question'], entities_from_query=[])), encoding='utf-8')
            with patch.object(retrieval.LocalModels, 'candidates', return_value=candidate):
                status = retrieval.prepare(run)
            self.assertEqual(status['completed'], 1)
            frozen = retrieval.read(run / 'contexts/100.json')
            self.assertEqual(frozen['fallback'], 'no_chunk_candidates_empty_context')
            self.assertGreater(frozen['budget'], 0)
            for method in frozen['methods'].values():
                self.assertEqual(method['selected_chunk_ids'], [])
                self.assertEqual(method['prompt_tokens'], frozen['budget'])

    def test_no_entity_fallback_is_explicit_and_does_not_drop_question(self):
        chunk = next(iter(retrieval.read(retrieval.CACHE / 'kv_store_text_chunks.json')))
        query = dict(id='100', question='A deliberately entity-free local test?', type='Null')
        candidate = dict(id='100', question=query['question'], entities_from_query=[], answer_type_keywords=[],
            entity_results={}, relationship_results=[], chunk_results=[dict(id=chunk, distance=0.9)])
        def mocked_scores(model, question, pool, texts):
            model.ce_weights_sha256 = 'test-no-model'
            return {c: 1.0 for c in pool}
        with tempfile.TemporaryDirectory(prefix='full_acc_fallback_') as folder:
            run = Path(folder)
            (run / 'queries.json').write_text(json.dumps([query]), encoding='utf-8')
            (run / 'parsing').mkdir()
            (run / 'parsing/100.json').write_text(json.dumps(dict(status='returned', question=query['question'], entities_from_query=[])), encoding='utf-8')
            with patch.object(retrieval.LocalModels, 'candidates', return_value=candidate), patch.object(retrieval.LocalModels, 'cross_scores', mocked_scores):
                status = retrieval.prepare(run)
            self.assertEqual(status['completed'], 1)
            self.assertFalse(status['full_dataset_complete'])
            frozen = retrieval.read(run / 'contexts/100.json')
            self.assertEqual(frozen['fallback'], 'no_query_entities')
            for method in frozen['methods'].values():
                self.assertEqual(method['selected_chunk_ids'], [chunk])

    def test_old_66_exact_selection_replay_without_models(self):
        inputs = sorted((retrieval.H3 / 'inputs').glob('*.json'), key=lambda p: int(p.stem))
        self.assertEqual(len(inputs), 66)
        queries = [dict(id=p.stem, question=retrieval.read(p)['question'], type='Multi') for p in inputs]
        with tempfile.TemporaryDirectory(prefix='full_acc_replay_') as folder:
            run = Path(folder)
            (run / 'queries.json').write_text(json.dumps(queries), encoding='utf-8')
            result = retrieval.prepare(run, cache_only=True)
            self.assertEqual(result['completed'], 66)
            self.assertFalse(result['full_dataset_complete'])
            for query in queries:
                q = retrieval.read(run / 'contexts' / (query['id'] + '.json'))
                for arm in q['methods'].values():
                    self.assertLessEqual(arm['prompt_tokens'], q['budget'])
            self.assertEqual(retrieval.prepare(run, cache_only=True)['completed'], 66)


if __name__ == '__main__':
    unittest.main()
