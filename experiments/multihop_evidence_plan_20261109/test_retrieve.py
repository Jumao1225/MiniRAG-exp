import importlib.util
from pathlib import Path
import unittest
import numpy as np
import tiktoken

spec=importlib.util.spec_from_file_location('retrieval_under_test',Path(__file__).with_name('retrieve.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

class RetrievalTests(unittest.TestCase):
    def test_bm25_rare_term_and_no_hit(self):
        bm=m.BM25(['common rare','common common','other'])
        scores=bm.score('rare')
        self.assertGreater(scores[0],0)
        self.assertEqual(scores[1],0)
        self.assertTrue(np.all(bm.score('missing')==0))

    def test_stable_ties(self):
        self.assertEqual(m.ranked([1,2,2,0],3),[1,2,0])

    def test_packing_skips_oversize_and_counts_headers(self):
        enc=tiktoken.get_encoding('o200k_base')
        chunks=[dict(id='long',text='very long text '*100),dict(id='short',text='fact')]
        budget=len(enc.encode(m.render(chunks[1])))
        selected,context,trials=m.pack([0,1],chunks,enc,budget)
        self.assertEqual(selected,[1]); self.assertEqual(context,m.render(chunks[1]))
        self.assertFalse(trials[0]['accepted']); self.assertTrue(trials[1]['accepted'])
        self.assertLessEqual(len(enc.encode(context)),budget)

    def test_chunks_match_source_and_overlap_without_missing_nonwhitespace(self):
        path=m.RUN/'chunks.json'
        if not path.exists(): self.skipTest('prepare not run')
        corpus=m.read(m.ROOT/'dataset/MultiHop-RAG/raw/corpus.json')
        docs={r['url']:r['body'] for r in corpus}
        mapping={r['id']:r['url'] for r in m.read(m.ROOT/'dataset/MultiHop-RAG/document_manifest.json')}
        groups={}
        for c in m.read(path):
            body=docs[mapping[c['doc_id']]]
            self.assertEqual(c['body'],body[c['start']:c['end']])
            self.assertLessEqual(c['body_tokens'],384)
            groups.setdefault(c['doc_id'],[]).append(c)
        self.assertEqual(len(groups),609)
        for did,chunks in groups.items():
            body=docs[mapping[did]]; cursor=0
            for c in sorted(chunks,key=lambda x:x['start']):
                self.assertFalse(body[cursor:c['start']].strip())
                cursor=max(cursor,c['end'])
            self.assertFalse(body[cursor:].strip())

if __name__=='__main__': unittest.main()
