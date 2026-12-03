"""Pre-evaluation display correction: retain the adjacent question's own actor."""
from grounded_turn_graph import TurnGraph as BaseTurnGraph, POLICY as BASE_POLICY
from grounded_turn_graph import STAMP,cover,parse_turns,align_chunk,compare_time_bounds,relative_calendar

POLICY={**BASE_POLICY,'version':'turn-binding-v1.1','adjacent_actor':'explicit raw header and ambiguity status'}


class TurnGraph(BaseTurnGraph):
    def retrieve(self,*args,**kwargs):
        records,constraint=super().retrieve(*args,**kwargs)
        for row in records:
            previous=self.turns.get(row['adjacent_question_turn_id'])
            row['adjacent_speaker']=previous['speaker'] if previous else None
            row['adjacent_speaker_status']=previous['speaker_status'] if previous else None
            row['adjacent_header_witness']=(self.docs[previous['doc_id']]['content'][previous['start']:previous['header_end']].strip() if previous else None)
        return records,constraint

    def export(self):
        result=super().export();result['policy']=POLICY;return result
