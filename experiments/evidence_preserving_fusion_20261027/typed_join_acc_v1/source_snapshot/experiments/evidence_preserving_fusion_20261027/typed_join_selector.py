"""Typed source-address joins and conservative n-ary argument binding.

No labels, predictions, provider or model imports. All graph links retain source
identity. Lexical coverage is a limited guard, never semantic entity identity.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime
import re
import unicodedata
from constraint_selector import explicit_dates, MONTHS

POLICY=dict(version='typed-join-v1',argument_groups='all_distinctive_tokens_per_group',
    scope='same_witness_clause_or_explicit_source_participants',source_address='one_unambiguous_document',
    unknown_alias='do_not_invent_equivalence',max_chunks=30,global_entity_alignment=False,
    cross_document_event_merge=False,date_is_event_time=False)


def words(text):
    text=re.sub(r'([a-z])([A-Z])',r'\1 \2',text)
    text=''.join(c for c in unicodedata.normalize('NFKD',text) if not unicodedata.combining(c))
    return re.findall(r'[a-z0-9]+',text.lower())


def phrase(text):return ' '.join(words(text))


def arguments(slot):
    """Extract explicit pairs, not a statistical NER guess or a name dictionary."""
    text=slot['text'];groups=[]
    pair=re.search(r'\bbetween\s+(.+?)\s+and\s+(.+)$',text,re.I)
    if pair:
        left,right=pair[1].strip(),pair[2].strip(' .?!')
        # A trailing source date is metadata, not part of a participant's name.
        right=re.split(r'\s+(?:on|at|regarding|about)\s+',right,1,flags=re.I)[0]
        named=lambda s:bool(re.fullmatch(r'[A-Z][\w’\'-]*(?:\s+(?:[A-Z][\w’\'-]*|of|the|&)){0,7}',s))
        if named(left) and named(right):
            a,b=words(left),words(right);shared=set(a)&set(b)
            distinctive=[[w for w in x if w not in shared] for x in [a,b]]
            if all(distinctive):
                before=text[:pair.start()].lower()
                kind='participants' if re.search(r'\b(?:conversation|discussion|meeting)\s*$',before) else 'topic_pair'
                groups.append(dict(kind=kind,surfaces=[left,right],tokens=distinctive))
    versus=re.search(r'\b([A-Z][\w\'-]*(?:\s+[A-Z][\w\'-]*){0,5})\s+(?:vs\.?|versus)\s+([A-Z][\w\'-]*(?:\s+[A-Z][\w\'-]*){0,5})',text)
    if versus:
        a,b=words(versus[1]),words(versus[2]);shared=set(a)&set(b)
        distinctive=[[w for w in x if w not in shared] for x in [a,b]]
        if all(distinctive):groups.append(dict(kind='topic_pair',surfaces=[versus[1],versus[2]],tokens=distinctive))
    for match in re.finditer(r'["“]([^"”\n]{2,100})["”]',text):
        if re.search(r'[A-Z]',match[1]):groups.append(dict(kind='quoted_name',surfaces=[match[1]],tokens=[words(match[1])]))
    return groups


def check_arguments(slot,witness,document):
    result=[];body=set(words(witness['quote']))
    speaker_words=[set(words(m[1])) for m in re.finditer(r'^([^:\n]{1,80}):',document,re.M) if m[1]!='Time']
    for group in arguments(slot):
        hits=[]
        for surface,tokens in zip(group['surfaces'],group['tokens']):
            if group['kind']=='participants':matched=any(set(words(surface))<=w for w in speaker_words)
            elif group['kind']=='quoted_name':matched=(' '+phrase(surface)+' ') in (' '+phrase(witness['quote'])+' ')
            else:matched=all(word in body for word in tokens)
            hits.append(matched)
        result.append({**group,'covered':hits,'eligible':all(hits)})
    return dict(eligible=all(r['eligible'] for r in result),checks=result,
        status='no_explicit_argument_constraint' if not result else 'limited_argument_coverage',
        semantic_entailment=False)


def proposal_gate(trace,docs):
    group=trace.get('chosen_group')
    if not group:return dict(eligible=True,checks=[],reason='no_proposed_intervention')
    slots=trace['query_constraints']['slots']
    if len(slots)!=len(group['witnesses']):raise ValueError('Slot/witness binding mismatch')
    checks=[check_arguments(s,w,docs[w['doc_id']]['content']) for s,w in zip(slots,group['witnesses'])]
    return dict(eligible=all(c['eligible'] for c in checks),checks=checks,
        reason='argument_coverage_pass' if all(c['eligible'] for c in checks) else 'unverified_argument_group_fallback_to_hybrid')


def date_spans(text):
    patterns=[r'\b20\d{2}[-/]\d{1,2}[-/]\d{1,2}(?![A-Za-z0-9])',r'(?<!\w)20\d{6}(?![A-Za-z0-9])',
        r'\b(?:'+'|'.join(MONTHS)+r')\s+\d{1,2}(?:st|nd|rd|th)?(?:,)?\s+20\d{2}\b']
    values=[]
    for pattern in patterns:
        for m in re.finditer(pattern,text,re.I):
            normalized=explicit_dates(m[0])
            if normalized:values.append((m.start(),m.end(),normalized[0]))
    return sorted(set(values))


def source_address(question):
    """A source-location operator, deliberately distinct from event-time inference."""
    dates=date_spans(question)
    if len({d for _,_,d in dates})!=1:return dict(enabled=False,reason='missing_or_multiple_source_dates')
    if re.match(r'^\s*(?:Did|Does|Do|Was|Were|Is|Are|Has|Have)\b',question,re.I):
        return dict(enabled=False,reason='event_comparison_or_yes_no_not_source_address')
    start,end,day=dates[0];prefix=question[:start]
    locator=re.search(r'\b(conversation|discussion|chat|messages?|reach(?:es|ed|ing)?\s+out|contact(?:s|ed)?)\b([^?.!]{0,120})\b(?:on|dated|at)\s*$',prefix,re.I)
    if not locator:return dict(enabled=False,reason='date_not_attached_to_source_locator')
    if re.search(r'\b(?:installed|scheduled|received|arrived|delivered|held|happened)\b',locator[2],re.I):
        return dict(enabled=False,reason='possible_event_date_attachment')
    clocks=[];occupied=[]
    for m in re.finditer(r'(?<!\d)(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b',question,re.I):
        h=int(m[1]);minute=int(m[2] or 0)
        if not 1<=h<=12 or minute>59:return dict(enabled=False,reason='invalid_clock')
        h=h%12+(12 if m[3].lower()=='pm' else 0)
        clocks.append(f'{h:02d}:{minute:02d}');occupied.append(m.span())
    for m in re.finditer(r'(?<!\d)(\d{1,2}):(\d{2})(?!\d)',question):
        if any(a<=m.start()<b for a,b in occupied):continue
        h,minute=int(m[1]),int(m[2])
        if h>23 or minute>59:return dict(enabled=False,reason='invalid_clock')
        clocks.append(f'{h:02d}:{minute:02d}')
    if len(set(clocks))>1:return dict(enabled=False,reason='multiple_clocks')
    if not clocks and re.search(r'\bat\s+\d{1,2}\b',question[end:],re.I):
        return dict(enabled=False,reason='ambiguous_clock_without_ampm')
    return dict(enabled=True,day=day,clock=clocks[0] if clocks else None,
        locator_text=locator[0],source_address_only=True,event_time_inferred=False)


class AddressGraph:
    def __init__(self,chunks,docs):
        self.chunks=chunks;self.docs=docs;self.by_day=defaultdict(list);self.by_stamp=defaultdict(list)
        self.doc_chunks=defaultdict(list);self.stamps={}
        for did,doc in docs.items():
            m=re.match(r'^Time:\s*(\d{8})_(\d{2}:\d{2})',doc['content'])
            if not m:continue
            self.by_day[m[1]].append(did);self.by_stamp[(m[1],m[2])].append(did)
            self.stamps[did]=(m[1],m[2])
        for cid,row in chunks.items():self.doc_chunks[row['full_doc_id']].append(cid)
        for ids in self.doc_chunks.values():
            ids.sort(key=lambda cid:(int(chunks[cid].get('chunk_order_index',0)),cid))

    def lookup(self,address,mode='index'):
        if not address['enabled']:return dict(status='not_activated',doc_ids=[],chunk_ids=[])
        day,clock=address['day'],address['clock']
        if mode=='index':ids=self.by_stamp.get((day,clock),[]) if clock else self.by_day.get(day,[])
        elif mode=='scan':ids=[d for d,s in self.stamps.items() if s[0]==day and (clock is None or s[1]==clock)]
        else:raise ValueError('Unknown address access mode')
        ids=sorted(ids)
        if len(ids)!=1:return dict(status='ambiguous_source_address' if ids else 'source_address_not_found',doc_ids=ids,chunk_ids=[])
        return dict(status='unique_source_address',doc_ids=ids,chunk_ids=list(self.doc_chunks[ids[0]]))

    def export(self):
        edges=[]
        for did,(day,clock) in sorted(self.stamps.items()):
            edges.extend([[did,'message_dated',day],[did,'message_timestamp',day+'_'+clock]])
        edges.extend([cid,'chunk_of',did] for did,ids in sorted(self.doc_chunks.items()) for cid in ids)
        return dict(version=POLICY['version'],source_time_nodes=len(self.by_stamp),day_nodes=len(self.by_day),
            document_nodes=len(self.stamps),chunk_nodes=len(self.chunks),edges=edges,
            interpretation='source-address graph, no event occurrence time or cross-document identity inferred')
