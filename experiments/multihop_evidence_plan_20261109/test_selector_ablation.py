"""Independently check incremental token packing against full-string encoding."""
from collections import defaultdict
import random
import unittest

from selector_ablation import inputs, pack, round_robin, tokens, uncovered


class SelectorReplayTest(unittest.TestCase):
    def test_overlap_split(self):
        self.assertEqual(uncovered(3, 20, [(0, 5), (8, 10), (10, 12), (15, 40)]),
                         [(5, 8), (12, 15)])

    def test_exact_packing(self):
        _, traces, chunks, bodies = inputs()
        questions = random.Random(20261111).sample(list(traces), 6)
        for qid in questions:
            pool = traces[qid]['stages']['reranked100']
            for budget, dedup in [(9000, False), (12000, False), (6000, True)]:
                order = round_robin(pool, chunks) if dedup else pool
                chosen, trials, context, _ = pack(order, chunks, bodies, budget, dedup)
                current = ''
                seen = defaultdict(list)
                expected = []
                for cid in order:
                    row = chunks[cid]
                    trial = trials[cid]
                    spans = trial['spans']
                    if not spans:
                        self.assertEqual(trial['reason'], 'overlap_only')
                        continue
                    body = '\n[…source gap…]\n'.join(
                        bodies[row['doc_id']][left:right] for left, right in spans)
                    block = f'[Source {cid}]\n' + row['text'][:-len(row['body'])] + body
                    attempted = current + ('\n\n' if current else '') + block
                    count = tokens(attempted)
                    self.assertEqual(count, trial['attempted_tokens'], (qid, budget, cid))
                    if count <= budget:
                        if dedup:
                            for left, right in spans:
                                self.assertTrue(all(right <= a or left >= b
                                                    for a, b in seen[row['doc_id']]))
                                seen[row['doc_id']].append((left, right))
                        current = attempted
                        expected.append(cid)
                self.assertEqual(expected, chosen)
                self.assertEqual(current, context)
