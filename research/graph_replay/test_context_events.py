"""No-network tests of temporal identity, provenance, and causal controls."""
import asyncio
import copy
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import core
import context_events as context
import experiment
from cli import demo_inputs
from diagnostics import fork_completed


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='test-context-',dir=Path(__file__).parent)
        self.patch=patch.object(core,'RUNS',Path(self.temp.name));self.patch.start()
        chunks,replies=demo_inputs()
        self.chunks=chunks
        values=[('20260121_10:00','tomorrow'),('20260122_10:00','tonight'),('20260201_10:00','tonight')]
        for cid,(stamp,relative) in zip(chunks,values):
            chunks[cid]['content']=f'Time: {stamp}\nALICE: Project Sun kickoff {relative} with BOB.'
        self.run=core.prepare('case',chunks,'synthetic','fixture')
        asyncio.run(core.capture('case',replies))
        self.manifest=core.read_json(self.run/'manifest.json')
        self.packs,_=core.records(self.run,self.manifest,chunks)
        self.responses={}
        for cid,pack in self.packs.items():
            span=chunks[cid]['content'].split('\n',1)[1]
            self.responses[cid]={'events':[{'label':'Project Sun kickoff','kind':'other',
                'relation_record_ids':[r['record_id'] for r in pack['relations']],
                'participants':[{'entity_name':name,'role':'participant','evidence_span':span}
                                for name in sorted({r[k] for r in pack['relations'] for k in ['src_id','tgt_id']})],
                'identity_anchor':'Project Sun kickoff','time_expression':'tomorrow' if cid=='chunk-demo-0' else 'tonight',
                'time_anchor':'message','coreference_span':None,'evidence_span':span,
                'fact_context':[{'relation_record_id':r['record_id'],'subject_role':'organizer','object_role':'participant',
                                'polarity':'planned','evidence_span':span} for r in pack['relations']]}]}

    def tearDown(self):
        self.patch.stop();self.temp.cleanup()

    def capture(self):
        return asyncio.run(context.capture_context('case',responses=self.responses))

    def test_relative_time_and_local_fusion_ablation_preserve_all_facts(self):
        self.capture();asyncio.run(context.capture_alignments('case'))
        events=context.fused_context_events('case')
        self.assertEqual(len(events),2)
        self.assertEqual(len(context.fused_context_events('case',False)),3)
        self.assertEqual(sorted(len(e['local_events']) for e in events),[1,2])
        first=[e for e in events if len(e['local_events'])==2][0]
        self.assertEqual({e['occurrence_time']['date'] for e in first['local_events']},{'2026-01-22'})
        self.assertEqual(len({e['message_time'] for e in first['local_events']}),2)
        self.assertEqual(len(first['relation_record_ids']),2)
        self.assertEqual(self.capture()['new_chunks'],0)
        report=asyncio.run(context.build_context_graph('case'))
        self.assertEqual(report['facts'],3)
        graph=context.checked(self.run/'context_graph/graph.json')
        self.assertEqual(sum(n['kind']=='fact' for n in graph['nodes'].values()),3)
        self.assertTrue(all(e['source'] in graph['nodes'] and e['target'] in graph['nodes'] for e in graph['edges']))

    def test_publication_time_is_not_occurrence_time_without_body_expression(self):
        value=context.normalize_occurrence(None,'2023-10-07T20:15:26+00:00')
        self.assertIsNone(value['date'])
        self.assertIsNone(context.normalize_occurrence('past month','2023-10-07')['date'])
        self.assertEqual(context.normalize_occurrence('tomorrow','2026-12-31')['date'],'2027-01-01')
        self.assertIsNone(context.normalize_occurrence('2026-02-30',None)['date'])

    def test_unsupported_span_and_roles_and_unknown_relations_are_rejected(self):
        cid='chunk-demo-0'
        for mutate in ['span','participant','fact']:
            value=copy.deepcopy(self.responses[cid]);event=value['events'][0]
            if mutate=='span':event['time_expression']='20260121_10:00'
            elif mutate=='participant':event['participants'][0]['entity_name']='INVENTED'
            else:event['fact_context'][0]['relation_record_id']='unknown'
            with self.assertRaises(ValueError):context.validate_frames(value,self.packs[cid],self.chunks[cid])

    def test_cluster_guard_blocks_unknown_date_as_transitive_bridge(self):
        self.responses['chunk-demo-1']['events'][0]['time_expression']=None
        self.responses['chunk-demo-1']['events'][0]['identity_anchor']=None
        self.capture()
        events=context.local_frames('case');by_id={e['local_event_id']:e for e in events}
        replies={}
        for pair in context.candidate_pairs(events):
            a,b=by_id[pair['left']],by_id[pair['right']]
            replies[pair['pair_id']]={'decision':'same_event','left_evidence_span':a['evidence_span'],
                'right_evidence_span':b['evidence_span'],'reason':'synthetic bridge proposal'}
        asyncio.run(context.capture_alignments('case',responses=replies,mode='model'))
        fused=context.fused_context_events('case')
        self.assertEqual(len(fused),2)
        self.assertTrue(all(len({e['occurrence_time']['date'] for e in g['local_events'] if e['occurrence_time']['date']})<=1 for g in fused))
        self.assertTrue(context.checked(self.run/'context_fused_events.json')['cluster_conflict_rejections'])

    def test_pair_review_is_blinded_and_requires_real_labels(self):
        self.capture();asyncio.run(context.capture_alignments('case'))
        context.export_pairs('case',100)
        review=core.read_json(self.run/'context_pair_review/pairs_for_review.json')
        self.assertTrue(all('decision' not in p and 'rule_decision' not in p for p in review))
        labels=self.run/'context_pair_review/labels.csv'
        with self.assertRaisesRegex(ValueError,'No human-reviewed'):context.score_pairs('case',labels)
        with labels.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
        pairs={p['pair_id']:p for p in context.candidate_pairs(context.local_frames('case'))}
        for row in rows:
            row['reviewed']='yes';row['label']=pairs[row['pair_id']]['rule_decision']
        from diagnostics import write_csv
        write_csv(labels,['pair_id','label','reviewed','notes'],rows)
        result=context.score_pairs('case',labels)
        self.assertEqual(result['precision'],1)
        self.assertEqual(result['recall'],1)

    def test_four_groups_use_same_candidates_and_context_events(self):
        self.capture();asyncio.run(context.capture_alignments('case'))
        path=self.run/'fixture_queries.json'
        core.write_json(path,[{'id':'q','question':'Project Sun kickoff ALICE BOB?', 'answer':'SECRET_GOLD',
                             'type':'Multi','evidence':'20260121_10:00<and>20260122_10:00'}])
        experiment.freeze_queries('case',path)
        asyncio.run(experiment.capture_candidates('case',lexical=True,top_k=2))
        result=asyncio.run(experiment.compare('case',groups=['A','B','C_local','C'],event_backend='context'))
        self.assertEqual(set(result),{'A','B','C_local','C'})
        self.assertTrue(all(r['retrieval_errors']==0 for r in result.values()))
        self.assertEqual(result['C']['settings'],result['C_local']['settings'])
        self.assertEqual(result['C']['settings']['event_backend'],'context')
        for pair in ['A_vs_B','B_vs_C_local','C_local_vs_C','B_vs_C']:
            report=core.read_json(self.run/f'comparison/{pair}.json')
            self.assertEqual(len(report['paired_queries']),1)
            self.assertIn('average_recall',report['right_minus_left'])

    def test_model_frame_inputs_exclude_questions_and_gold(self):
        owner=self
        class Client:
            fingerprint={'model':'fixture'}
            async def complete(self,prompt):
                self_input=json.loads(prompt[len(context.FRAME_PROMPT)+1:])
                owner.assertEqual(set(self_input),{'text','context_times','entities','relations'})
                cid=next(cid for cid,c in owner.chunks.items() if c['content']==self_input['text'])
                return json.dumps(owner.responses[cid])
        result=asyncio.run(context.capture_context('case',client=Client()))
        self.assertTrue(result['complete'])

    def test_fork_preserves_completed_tape_and_refuses_live_source(self):
        (self.run/'capture.lock').write_text('123',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'still running'):fork_completed('case','forked')
        (self.run/'capture.lock').unlink()
        result=fork_completed('case','forked')
        self.assertEqual(result['reused_chunks'],3)
        fork,manifest,chunks=core.load_run('forked')
        copied,_=core.records(fork,manifest,chunks)
        self.assertEqual(copied,self.packs)
        self.assertFalse((fork/'context_events').exists())


if __name__=='__main__':unittest.main()
