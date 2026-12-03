"""Rule-bound speech/event observations; unknown identity/time is preserved.

No Gold, model, provider or reviewer imports. Passing rules is not entailment.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import datetime,timedelta
import hashlib
import re
from constraint_selector import SourceGraph as SourceGraphV1, POLICY as POLICY_V1, terms, query_slots, MONTHS, explicit_dates

POLICY={**POLICY_V1,'version':'event-binding-v2','body_only_object_terms':True,
        'guard_order':['named_direct_speaker','action_compatibility','object_terms','completion'],
        'cross_document_event_merge':False,'semantic_entailment':'not_established'}

GENERIC=set('upcoming already reminder remind notification notify announce announcement recommend suggestion '
    'suggest thank thanks request requested ask asking want wanted plan planning get getting learn learns '
    'agree agreed accept accepted share shared send sent tell told hear heard discuss discussion '
    'play playing pause introduction introduce introduced occur changes change condition conditions '
    'temporary soon due quick ever also really'.split())
ACTION_PATTERNS={
    'thank':r'\b(?:thanks?|thank you|appreciate)\b',
    'follow_up':r'\bfollow(?:ing)? up\b|\bget back to you\b|\bcheck with\b|\bkeep you posted\b',
    'remind':r'\bremind(?:er|ing)?\b',
    'notify':r'\bwanted to let\b.*?\bknow\b|\bheads[- ]up\b|\b(?:quick|an|the) update\b|\bthere will be\b',
    'announce':r'\b(?:announce|announced|postponed|postpone|delayed)\b',
    'confirm':r'\bconfirm(?:ing|ed)?\b',
    'book':r'\bbook(?:ed|ing)?\b',
    'transfer':r'\btransfer(?:red|ring)?\b',
    'receive':r'\breceiv(?:e|ed|ing)\b',
    'arrive':r'\btouched down\b|\barriv(?:e|ed|ing)\b|\b(?:have|has) been to\b|\bpics I took\b',
    'install':r'\binstall(?:ed|ing|ation)?\b',
    'operational':r'\bworking (?:great|well|fine)\b',
    'invite':r'\bjoin me\b|\bwanna\b|\bwould you like\b|\bwant to (?:join|come|go|grab)\b',
    'accept':r'\b(?:works for me|sounds (?:good|great|perfect)|I.m (?:in|down))\b',
    'suggest':r'\brecommend\b|\bsuggest\b|\bhow about\b|\bwhat do you think about\b',
    'request':r'\b(?:can|could|would) (?:you|we)\b|\bwas (?:just )?wondering\b|\bis it possible\b',
}
COMPAT={
    'remind':{'remind'},'thank':{'thank'},'ask':{'request','suggest'},
    'intent_request':{'request'},'notify':{'notify','announce','remind','transfer','receive','arrive','confirm'},
    'announce':{'announce','notify'},'confirm':{'confirm'},'book':{'book'},
    'transfer':{'transfer'},'receive':{'receive'},'arrive':{'arrive'},'install':{'install'},
    'install_completed':{'install'},'invite':{'invite','suggest'},'accept':{'accept'},
    'suggest':{'suggest'},'discuss':{'statement','request','suggest','confirm','announce','notify'},
}


def raw_words(text):
    return re.findall(r'[a-z]+',re.sub(r'([a-z])([A-Z])',r'\1 \2',text).lower())


def actor_key(text):
    return ''.join(raw_words(text))


def action_requested(text):
    choices=[('remind',r'\bremind(?:er)?\b'),('thank',r'\bthank(?:ing|ed)?\b'),
        ('transfer',r'\btransfer(?:red)?\b'),('receive',r'\breceiv(?:e|ed)\b'),
        ('arrive',r'\barriv(?:e|ed)\b|\bever been to\b'),
        ('install_completed',r'\b(?:been|actually) installed\b'),
        ('intent_request',r'\bplanning (?:on )?getting\b'),
        ('invite',r'\binvit(?:e|ed|ing)\b'),('accept',r'\bagree\b'),
        ('ask',r'\bask(?:ing|ed)?\b|\brequest(?:ed|ing)?\b'),
        ('suggest',r'\brecommend\b|\bpropos(?:e|ed)\b|\bsuggest\b'),
        ('announce',r'\bannounc(?:e|ed|ement)\b'),('book',r'\bbook(?:ing|ed)?\b'),
        ('confirm',r'\bconfirm\b'),('discuss',r'\bdiscuss(?:ed|ion)?\b|\bdebate\b'),
        ('notify',r'\bmessage\b|\binform(?:ed)?\b|\btell\b|\btold\b'),
        ('install',r'\binstall(?:ation|ed)?\b')]
    return next((a for a,p in choices if re.search(p,text,re.I)),None)


def modality(text,action):
    t=text.replace('’',"'")
    negative=bool(re.search(r"\b(?:not|never|haven't|hasn't|didn't|if)\b",t,re.I))
    future=bool(re.search(r'\b(?:will|would|going to|coming to|next week|set for)\b',t,re.I))
    if negative or '?' in t:
        return 'unknown'
    if future:
        return 'planned'
    done=bool(re.search(r"\b(?:I(?:'ve| have| had)?|we(?:'ve| have)?)\b.*\b(?:received|transferred|arrived|booked)\b|"
        r'\bjust touched down\b|\b(?:have|has) been to\b|\bpics I took\b|'
        r'\b(?:was|were|have been|has been|already) installed\b',t,re.I))
    return 'completed' if done else 'unknown'


class SourceGraph(SourceGraphV1):
    def __init__(self,chunks,docs):
        super().__init__(chunks,docs)
        self.turns=self.records
        names=defaultdict(set)
        for row in self.turns:
            if row['speaker']:
                names[tuple(raw_words(row['speaker']))].add(actor_key(row['speaker']))
        self.names=dict(names)
        self.first_aliases=defaultdict(set)
        for words,keys in self.names.items():
            if words and len(words[0])>=3 and words[0] not in MONTHS:
                self.first_aliases[words[0]].update(keys)
        self.records=[]; self.by_chunk=defaultdict(list); self.postings=defaultdict(set)
        self.doc_speakers=defaultdict(set)
        self.doc_stamps={d:(m.group(1) if (m:=re.match(r'^Time:\s*(\d{8}_\d{2}:\d{2})',v['content'])) else None)
                         for d,v in docs.items()}
        for turn in self.turns:
            if turn['speaker']:
                self.doc_speakers[turn['doc_id']].add(actor_key(turn['speaker']))
        for turn in self.turns:
            prefix=re.match(r'^([^:]{1,80}):\s*',turn['quote'])
            body_start=prefix.end() if prefix else 0
            body=turn['quote'][body_start:]
            for segment in re.finditer(r'[^.!?\n]+(?:[.!?]+|$)',body):
                text=segment.group().strip()
                if not text:
                    continue
                lead=len(segment.group())-len(segment.group().lstrip())
                start=turn['start']+body_start+segment.start()+lead
                end=start+len(text)
                assert chunks[turn['chunk_id']]['content'][start:end]==text
                actions=[]
                for family,pattern in ACTION_PATTERNS.items():
                    match=re.search(pattern,text,re.I)
                    if match:
                        actions.append((family,match.span()))
                # An acknowledgement of a reminder is not a new reminder.
                if re.match(r'^(?:thanks?|thank you|I appreciate)\b',text,re.I):
                    actions=[x for x in actions if x[0]=='thank']
                if not actions:
                    actions=[('statement',(0,len(text)))]
                parent=docs[turn['doc_id']]['content']
                full_start=parent.find(text)
                unique=full_start>=0 and parent.find(text,full_start+1)<0
                for family,anchor in actions:
                    location=[turn['doc_id'],full_start,full_start+len(text)] if unique else [turn['chunk_id'],start,end]
                    event_id='event-'+hashlib.sha256(repr([location,family]).encode()).hexdigest()[:24]
                    status=modality(text,family)
                    event_time=None
                    if family=='receive' and status=='completed' and re.search(r'\byesterday\b',text,re.I) and turn['message_day']:
                        day=datetime.strptime(turn['message_day'],'%Y%m%d')-timedelta(days=1)
                        event_time=dict(date=day.strftime('%Y%m%d'),precision='day',basis='explicit_yesterday_relative_to_message_day')
                    row={**turn,'record_id':'frame-'+hashlib.sha256(repr([turn['record_id'],start,end,family]).encode()).hexdigest()[:24],
                        'turn_record_id':turn['record_id'],'event_observation_id':event_id,
                        'start':start,'end':end,'quote':text,'action_family':family,
                        'action_anchor_start':start+anchor[0],'action_anchor_end':start+anchor[1],
                        'actor_surface_key':actor_key(turn['speaker']) if turn['speaker'] else None,
                        'status_hint':status,'speech_event_observed':True,'event_time':event_time,
                        'source_timestamp':self.doc_stamps[turn['doc_id']],
                        'literal_dates':explicit_dates(text),
                        'parent_doc_span':[full_start,full_start+len(text)] if unique else None,
                        'event_identity_basis':'same_exact_parent_source_span_and_action' if unique else 'chunk_local_no_merge',
                        'counter':Counter(terms(text))}
                    index=len(self.records); self.records.append(row); self.by_chunk[row['chunk_id']].append(index)
                    for word in row['counter']:
                        self.postings[word].add(index)
        self.n=len(self.records); self.avgdl=sum(sum(r['counter'].values()) for r in self.records)/max(1,self.n)
        self.df={word:len(ids) for word,ids in self.postings.items()}
        self.last_guard_counts=Counter()

    def actor_mentions(self,text):
        words=raw_words(text); found=[]
        for name,keys in sorted(self.names.items(),key=lambda item:-len(item[0])):
            for i in range(len(words)-len(name)+1):
                if tuple(words[i:i+len(name)])==name:
                    found.append((i,i+len(name),set(keys),set(name)))
        capitals=set(w.lower() for w in re.findall(r'\b[A-Z][a-z]{2,}\b',re.sub(r'([a-z])([A-Z])',r'\1 \2',text)))
        for i,word in enumerate(words):
            if word in capitals and word in self.first_aliases and not any(a<=i<b for a,b,_,_ in found):
                found.append((i,i+1,set(self.first_aliases[word]),{word}))
        return sorted(found,key=lambda item:(item[0],-(item[1]-item[0])))

    def enrich_slots(self,parsed):
        enriched=[]; prior=set()
        for slot in parsed['slots']:
            mentions=self.actor_mentions(slot['text'])
            person_words=set().union(*(m[3] for m in mentions)) if mentions else set()
            text=re.sub(r'^(?:Did|Does|Do|Was|Were|Is|Has|Have)\s+','',slot['text'],flags=re.I)
            pronoun=bool(re.match(r'^(?:he|she|they)\b',text,re.I))
            subject=set(prior) if pronoun else (set(mentions[0][2]) if mentions else set())
            # Conjoined subject before the speech verb; later names are recipients.
            conjunction=bool(re.match(r'^(?:he|she|they)\s+and\b',text,re.I))
            if conjunction and mentions:
                subject.update(mentions[0][2])
            action=action_requested(slot['text'])
            topic=[w for w in slot['terms'] if w not in person_words and w not in GENERIC]
            enriched.append({**slot,'subject_surface_candidates':sorted(subject),
                'subject_binding':'pronoun_candidate_from_previous_slot' if pronoun else 'surface_name_candidate' if subject else 'unknown',
                'requested_action':action,'object_terms':topic,
                'joint_subject':conjunction})
            if subject:
                prior=subject
        return {**parsed,'slots':enriched,'interpretation':'source_bound_event_observations_with_explicit_compatibility_guards_not_full_entailment'}

    def check(self,slot,row):
        reasons=[]; unknown=[]
        subjects=set(slot['subject_surface_candidates'])
        if subjects and row['actor_surface_key'] not in subjects:
            reasons.append('named_direct_speaker_mismatch')
        if not subjects:
            unknown.append('query_actor_or_role_unknown')
        if slot['joint_subject'] and not subjects<=self.doc_speakers[row['doc_id']]:
            reasons.append('joint_participants_not_in_source_document')
        action=slot['requested_action']
        if action and row['action_family'] not in COMPAT[action]:
            reasons.append('action_family_mismatch')
        if not action:
            unknown.append('query_action_unknown')
        words=[w for w in slot['object_terms'] if self.df.get(w,0)/max(1,self.n)<=0.10]
        hits=sorted(w for w in words if row['counter'].get(w))
        if not words or len(hits)<min(2,len(words)):
            reasons.append('insufficient_body_object_evidence')
        if action=='install_completed' and row['status_hint']!='completed':
            reasons.append('no_direct_completed_installation_observation')
        if action in ('receive','arrive') and slot['status']=='completed' and row['status_hint']!='completed':
            reasons.append('requested_completion_not_source_grounded')
        return dict(eligible=not reasons,failed_checks=reasons,unknown_checks=unknown,
            matched_object_terms=hits,object_query_terms=words,
            semantic_entailment='not_established_by_rule_checks')

    def candidates(self,slot,pool,hybrid_rank,mode):
        if mode=='scan':
            indices=[i for cid in pool for i in self.by_chunk[cid]]
        elif mode=='index':
            possible=set()
            for word in slot['object_terms']:
                possible.update(self.postings.get(word,()))
            p=set(pool); indices=sorted(i for i in possible if self.records[i]['chunk_id'] in p)
        else:
            raise ValueError(mode)
        accepted=[]; counts=Counter()
        for i in indices:
            row=self.records[i]; decision=self.check(slot,row)
            if not decision['eligible']:
                counts.update(decision['failed_checks']);continue
            dates=set(slot['dates']); message=bool(dates and row['message_day'] in dates)
            literal=bool(dates & set(row['literal_dates']))
            state=bool(slot['status'] and row['status_hint']==slot['status'])
            score=self.bm25(row,decision['object_query_terms'])
            key=(-int(message or literal),-int(state),-score,hybrid_rank[row['chunk_id']],row['record_id'])
            info={k:v for k,v in row.items() if k!='counter'}
            info.update(guard_checks=decision,matched_terms=decision['matched_object_terms'],bm25=score,
                        date_match_message_day=message,date_match_literal=literal,requested_state_hint_match=state,
                        query_guard={k:slot[k] for k in ['requested_action','subject_surface_candidates','subject_binding','object_terms','joint_subject']},
                        semantic_status='source_bound_candidate_passes_limited_rules_not_verified_proof')
            accepted.append((key,info))
        accepted.sort(key=lambda item:item[0]); result=[];seen=set()
        for _,row in accepted:
            if row['chunk_id'] in seen:
                continue
            row['slot_candidate_rank']=len(result)+1;result.append(row);seen.add(row['chunk_id'])
            if len(result)==5:
                break
        self.last_guard_counts=counts
        return result

    def bundles(self,parsed,pool,hybrid_order,mode):
        return super().bundles(self.enrich_slots(parsed),pool,hybrid_order,mode)

    def export(self):
        value=super().export()
        events=defaultdict(list); aliases=defaultdict(set)
        for row in self.records:
            events[row['event_observation_id']].append(row['record_id'])
            if row['speaker']:
                aliases[row['actor_surface_key']].add(row['speaker'])
        value.update(event_nodes=[dict(event_id=e,observation_record_ids=ids) for e,ids in sorted(events.items())],
            identity_candidate_views=[dict(surface_key=k,original_surfaces=sorted(v),status='formatting_candidate_not_confirmed_identity') for k,v in sorted(aliases.items())],
            interpretation='source-bound event observations; exact source duplicates only; no cross-document semantic event fusion or entity disambiguation claimed')
        value['edges'].extend([r['record_id'],'observes',r['event_observation_id']] for r in self.records)
        return value
