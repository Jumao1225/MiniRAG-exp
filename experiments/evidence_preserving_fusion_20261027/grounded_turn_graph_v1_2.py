"""Generic query-parser correction; no label-dependent case branches."""
import re
from grounded_turn_graph_v1_1 import TurnGraph as PreviousTurnGraph, POLICY as PREVIOUS_POLICY
from grounded_turn_graph import STAMP,cover

POLICY={**PREVIOUS_POLICY,'version':'turn-binding-v1.2',
    'query_parser_fix':'trailing-s possessive and contraction-fragment stop tokens'}
FRAGMENTS={'s','t','re','ve','ll','d','m'}


class TurnGraph(PreviousTurnGraph):
    def query(self,question):
        parsed=super().query(question)
        if not parsed['enabled'] and parsed['reason']=='no_unique_explicit_speaker':
            edits=[]
            for pattern in self.actor_patterns.values():
                for match in pattern.finditer(question):
                    if re.search(r'\b(?:is|are)\s*$',question[:match.start()],re.I) and re.match(r"[’'](?=\s)",question[match.end():]):
                        edits.append(match.end()+1)
            if edits:
                normalized=question
                for offset in sorted(set(edits),reverse=True):normalized=normalized[:offset]+'s'+normalized[offset:]
                parsed=super().query(normalized)
                parsed['possessive_marker_normalized']=True
        if parsed['enabled']:
            parsed['terms']=[t for t in parsed['terms'] if t not in FRAGMENTS]
            if not parsed['terms']:parsed.update(enabled=False,reason='no_informative_terms')
        return parsed

    def export(self):
        result=super().export();result['policy']=POLICY;return result
