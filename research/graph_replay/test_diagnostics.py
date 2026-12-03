"""Diagnostic sampling and full-corpus preparation must not leak gold to chunks."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import core
import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='test-diagnostics-',dir=Path(__file__).parent)
        self.root=Path(self.temp.name)
        self.patches=[patch.object(core,'RUNS',self.root),patch.object(diagnostics,'DIAGNOSTICS',self.root/'diagnostics')]
        for p in self.patches:p.start()

    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.temp.cleanup()

    def test_reproducible_stratified_packets_and_public_questions(self):
        li=[{'id':str(i),'question':('before' if i%2 else 'Who')+' question '+str(i), 'type':'Multi',
             'answer':'SECRET_GOLD','evidence':'20260101_10:00'} for i in range(20)]
        multi=[{'id':str(i),'question':'question '+str(i),'type':kind,'answer':'SECRET_GOLD',
                'evidence':[{'url':'https://example.invalid/doc'}]} for i,kind in enumerate(['inference_query','comparison_query','temporal_query']*5)]
        def queries(path):return li if 'LiHua-World' in str(path) else multi
        def corpus(dataset):return [{'id':'https://example.invalid/doc','text':'Time: 20260101_10:00\nALICE: ordinary source text.'}]
        with patch.object(diagnostics,'load_queries',side_effect=queries),patch.object(diagnostics,'corpus',side_effect=corpus):
            first=diagnostics.prepare_diagnostics('one',6,42)
            second=diagnostics.prepare_diagnostics('two',6,42)
        a,b=Path(first['directory']),Path(second['directory'])
        self.assertEqual(core.read_json(a/'cases_for_review.json'),core.read_json(b/'cases_for_review.json'))
        public=core.read_json(a/'questions.json')
        self.assertEqual(len(public),12)
        self.assertTrue(all(set(q)=={'id','dataset','question'} for q in public))
        self.assertNotIn('SECRET_GOLD',(a/'questions.json').read_text())
        self.assertTrue(all(c['query']['id'] not in {'2','11'} for c in core.read_json(a/'cases_for_review.json') if c['dataset']=='LiHua-World'))

    def test_all_documents_are_chunked_even_if_not_in_any_query(self):
        docs=[{'id':'doc-one','text':'Time: 20260101_10:00\nfirst ordinary text'},
              {'id':'doc-unqueried','text':'published_at: 2023-10-07\nsecond ordinary source'}]
        encoder=SimpleNamespace(encode=lambda text:list(text.encode()),decode=lambda tokens:bytes(tokens).decode())
        with patch.object(diagnostics,'corpus',return_value=docs),patch.dict('sys.modules',{'tiktoken':SimpleNamespace(encoding_for_model=lambda _:encoder)}):
            report=diagnostics.prepare_corpus('all-documents','LiHua-World','fixture',chunk_size=30,overlap=5)
        run,manifest,chunks=core.load_run('all-documents')
        self.assertEqual(report['documents'],2)
        self.assertEqual({c['context_metadata']['document_id'] for c in chunks.values()},{'doc-one','doc-unqueried'})
        self.assertEqual(len(manifest['document_batches']),2)


if __name__=='__main__':unittest.main()
