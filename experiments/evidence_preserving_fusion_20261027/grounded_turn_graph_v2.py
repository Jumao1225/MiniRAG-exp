"""Controlled display ablation: close over the same-speaker parent turn.

Ranking remains exactly v1.2. This is not semantic coreference resolution.
"""
from grounded_turn_graph_v1_2 import TurnGraph as FragmentGraph, POLICY as FRAGMENT_POLICY
from grounded_turn_graph import STAMP,cover

POLICY={**FRAGMENT_POLICY,'version':'turn-binding-v2-turn-closure',
    'display_closure':'complete parent turn when <=900 chars and fully supported by allowed chunks',
    'ranking_unchanged':'v1.2 fragment score; no re-scoring after closure',
    'semantic_coreference':False}


class TurnGraph(FragmentGraph):
    def retrieve(self,question,allowed_chunks,scores,mode='graph',limit=3):
        records,constraint=super().retrieve(question,allowed_chunks,scores,mode,limit)
        allowed=set(allowed_chunks)
        for record in records:
            turn=self.turns[record['turn_id']];document=self.docs[record['doc_id']]['content']
            record['ranking_fragment_start']=record['start'];record['ranking_fragment_end']=record['end']
            record['ranking_fragment_quote']=record['quote'];record['ranking_score_basis']='frozen_v1.2_fragment'
            record['display_closure']='fragment_unchanged'
            spans=[s for s in self.doc_segments[record['doc_id']] if s['chunk_id'] in allowed]
            if len(turn['body'])>POLICY['max_quote_chars']:
                record['closure_reason']='complete_turn_exceeds_display_limit';continue
            required=cover(spans,turn['start'],turn['body_end'])
            if required is None:
                record['closure_reason']='complete_turn_not_visible_in_allowed_chunks';continue
            record.update(start=turn['body_start'],end=turn['body_end'],quote=document[turn['body_start']:turn['body_end']],
                required_chunk_ids=list(dict.fromkeys(record['required_chunk_ids']+required)),
                display_closure='complete_same_speaker_turn',closure_reason='exact_parent_turn_covered')
        return records,constraint

    def export(self):
        result=super().export();result['policy']=POLICY;return result
