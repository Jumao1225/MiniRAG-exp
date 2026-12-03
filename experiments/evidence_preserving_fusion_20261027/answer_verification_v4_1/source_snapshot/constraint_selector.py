"""Gold-free source-record graph and explicit-constraint candidate assembly.

Only standard-library imports. Status/date matches are ranking hints, not facts.
The scan and index paths deliberately share information and deterministic rules.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import itertools
import math
import re

VERSION = 'source-constraints-v1'
POLICY = dict(version=VERSION, bm25_k1=1.2, bm25_b=0.75, per_slot_chunks=5,
              max_slots=2, max_chunks=30, common_term_df_fraction=0.10,
              date_and_state='soft_hints_only', entity_alignment=False)
STOP = set('a an the this that these those i me my we our you your he his she her it its they them their '
    'what who whom whose when where why which how did does do is are was were be been being have has had '
    'can could would should will may might must to of in on at for with by as from into about and or '
    'if than then so very just ever any some all both each not before after between during '
    'li hua s t d m re ve ll tell tells told say says said ask asks asked asking send sends sent '
    'message messages conversation conversations discussion discussions discuss discussed '
    'please let know time date day days long interval more less total new next first last '
    'occur occurred according regarding'.split())
LEMMA = dict(booking='book',booked='book',books='book',planning='plan',planned='plan',plans='plan',
    receiving='receive',received='receive',receives='receive',arrived='arrive',arriving='arrive',
    installed='install',installing='install',installation='install',schedules='schedule',scheduling='schedule',
    scheduled='schedule',changes='change',changed='change',changing='change',discussing='discuss',
    recommendations='recommendation',recommends='recommend',recommended='recommend',
    suggests='suggest',suggested='suggest',suggesting='suggest',details='detail',
    curtains='curtain',windows='window',measurements='measurement',measured='measure',measuring='measure',
    photos='photo',pictures='picture',reminders='reminder',transferred='transfer',transferring='transfer',
    confirms='confirm',confirmed='confirm',confirming='confirm',meetings='meeting',
    thanking='thank',thanks='thank',thanked='thank',delivered='deliver',deliveries='delivery')
MONTHS = {m.lower():i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}


def terms(text):
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    words = re.findall(r'[A-Za-z]+|\d+', text.lower())
    return [LEMMA.get(w,w) for w in words if w not in STOP and not (len(w)==8 and w.isdigit())]


def explicit_dates(text):
    candidates = []
    for m in re.finditer(r'\b(20\d{2})(\d{2})(\d{2})\b',text):
        candidates.append(tuple(map(int,m.groups())))
    for m in re.finditer(r'\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b',text):
        candidates.append(tuple(map(int,m.groups())))
    pattern = r'\b('+'|'.join(MONTHS)+r')\s+(\d{1,2})(?:st|nd|rd|th)?(?:,)?\s+(20\d{2})\b'
    for m in re.finditer(pattern,text,re.I):
        candidates.append((int(m[3]),MONTHS[m[1].lower()],int(m[2])))
    result=set()
    for y,m,d in candidates:
        try:
            result.add(datetime(y,m,d).strftime('%Y%m%d'))
        except ValueError:
            pass
    return sorted(result)


def source_status(text):
    if re.search(r"\b(?:not|never|don't|haven't|hasn't|won't|didn't|isn't|wasn't|if)\b",text,re.I) or '?' in text:
        return 'unknown'
    complete=bool(re.search(r'\b(?:have|has|had) (?:already )?received\b|\breceived it yesterday\b|'
        r'\bjust (?:touched down|got back|arrived)\b|\b(?:have|has) been to\b|'
        r'\bare installed now\b|\bis working great\b|\bpics I took\b|\balready transferred\b',text,re.I))
    planned=bool(re.search(r'\b(?:will|would|going to|plan to|planning|next week|want to|set for|coming to|let.s)\b',text,re.I))
    if complete and planned:
        return 'mixed'
    return 'completed' if complete else 'planned' if planned else 'unknown'


def requested_status(text):
    if re.search(r'\b(?:received|arrived|actually installed|been installed|ever been to|completed)\b',text,re.I):
        return 'completed'
    if re.search(r'\b(?:planning|plan to|planned|upcoming)\b',text,re.I):
        return 'planned'
    return None


def query_slots(question):
    q=question.rstrip(' ?')
    parts=None; relation=None
    if re.match(r'^(?:Did|Does|Do|Was|Were|Is|Has|Have)\b',q,re.I):
        m=re.search(r'\b(before|after)\b',q,re.I)
        if m:
            parts=[q[:m.start()],q[m.end():]]; relation=m[1].lower()
    if parts is None and re.search(r'\b(?:time|interval|days|long)\b',q,re.I):
        m=re.search(r'\bbetween\s+(.+?)\s+and\s+(.+)',q,re.I)
        if m:
            parts=[m[1],m[2]]; relation='between'
        else:
            m=re.search(r'\bfrom\s+(.+?)\s+to\s+(.+)',q,re.I)
            if m:
                parts=[m[1],m[2]]; relation='from_to'
    if parts is None:
        parts=[q]
    slots=[dict(slot=i,text=p.strip(),dates=explicit_dates(p),status=requested_status(p),terms=sorted(set(terms(p))))
           for i,p in enumerate(parts)]
    enabled=len(slots)==2 or any(s['dates'] or s['status']=='completed' for s in slots)
    return dict(enabled=enabled,relation=relation,slots=slots,
                interpretation='lexical_and_temporal_candidate_hints_not_a_semantic_proof')


class SourceGraph:
    def __init__(self,chunks,docs):
        self.records=[]; self.by_chunk=defaultdict(list); self.postings=defaultdict(set)
        self.doc_day={}; self.chunk_doc={cid:row['full_doc_id'] for cid,row in chunks.items()}
        for did,doc in docs.items():
            match=re.match(r'^Time:\s*(\d{8})_(\d{2}:\d{2})',doc['content'])
            self.doc_day[did]=match[1] if match else None
        for cid,chunk in sorted(chunks.items()):
            offset=0
            for line in chunk['content'].splitlines(keepends=True):
                raw=line.rstrip('\r\n')
                if raw.strip() and not raw.startswith('Time:'):
                    speaker=re.match(r'^([^:]{1,80}):\s*(.*)',raw)
                    row=dict(record_id='src-'+hashlib.sha256(f'{cid}:{offset}:{len(raw)}'.encode()).hexdigest()[:24],
                        chunk_id=cid,doc_id=chunk['full_doc_id'],start=offset,end=offset+len(raw),quote=raw,
                        speaker=speaker[1] if speaker else None,
                        message_day=self.doc_day[chunk['full_doc_id']],literal_dates=explicit_dates(raw),
                        status_hint=source_status(raw),event_time=None,
                        counter=Counter(terms(raw)))
                    assert chunk['content'][row['start']:row['end']]==raw
                    index=len(self.records); self.records.append(row); self.by_chunk[cid].append(index)
                    for term in row['counter']:
                        self.postings[term].add(index)
                offset+=len(line)
        self.n=len(self.records)
        self.avgdl=sum(sum(r['counter'].values()) for r in self.records)/max(1,self.n)
        self.df={term:len(ids) for term,ids in self.postings.items()}

    def bm25(self,row,words):
        n=self.n; dl=sum(row['counter'].values()); score=0.0
        for word in words:
            tf=row['counter'].get(word,0)
            if not tf:
                continue
            df=self.df.get(word,0)
            idf=math.log(1+(n-df+0.5)/(df+0.5))
            score+=idf*(tf*2.2)/(tf+1.2*(0.25+0.75*dl/self.avgdl))
        return score

    def candidates(self,slot,pool,hybrid_rank,mode):
        words=[w for w in slot['terms'] if self.df.get(w,0)/max(1,self.n)<=0.10]
        if not words:
            return []
        required=min(2,len(words)); poolset=set(pool)
        if mode=='scan':
            indices=[i for cid in pool for i in self.by_chunk[cid]]
        elif mode=='index':
            possible=set()
            for word in words:
                possible.update(self.postings.get(word,()))
            indices=sorted(i for i in possible if self.records[i]['chunk_id'] in poolset)
        else:
            raise ValueError(mode)
        rows=[]
        for i in indices:
            row=self.records[i]
            hits=sorted(w for w in words if row['counter'].get(w))
            if len(hits)<required:
                continue
            dates=set(slot['dates']); source_match=bool(dates and row['message_day'] in dates)
            literal_match=bool(dates & set(row['literal_dates']))
            state_match=bool(slot['status'] and row['status_hint']==slot['status'])
            bm25=self.bm25(row,words)
            sortkey=(-int(source_match or literal_match),-int(state_match),-bm25,
                     hybrid_rank[row['chunk_id']],row['record_id'])
            rows.append((sortkey,dict(record_id=row['record_id'],chunk_id=row['chunk_id'],doc_id=row['doc_id'],
                start=row['start'],end=row['end'],quote=row['quote'],speaker=row['speaker'],
                message_day=row['message_day'],event_time=None,status_hint=row['status_hint'],
                matched_terms=hits,date_match_message_day=source_match,date_match_literal=literal_match,
                requested_state_hint_match=state_match,bm25=bm25,semantic_status='unverified_candidate')))
        rows.sort(key=lambda item:item[0])
        distinct=[]; seen=set()
        for _,row in rows:
            if row['chunk_id'] in seen:
                continue
            row['slot_candidate_rank']=len(distinct)+1
            distinct.append(row); seen.add(row['chunk_id'])
            if len(distinct)==5:
                break
        return distinct

    def bundles(self,parsed,pool,hybrid_order,mode):
        rank={c:i+1 for i,c in enumerate(hybrid_order)}
        candidates=[self.candidates(s,pool,rank,mode) for s in parsed['slots']]
        if any(not cs for cs in candidates):
            return [],candidates
        combinations=[]
        for members in itertools.product(*candidates):
            ids=list(dict.fromkeys(r['chunk_id'] for r in members))
            sr=[r['slot_candidate_rank'] for r in members]
            key=(max(sr),sum(sr),max(rank[c] for c in ids),tuple(ids))
            combinations.append((key,dict(chunk_ids=ids,witnesses=list(members),
                complete_slots=True,semantic_proof_validity='not_established')))
        combinations.sort(key=lambda item:item[0])
        return [row for _,row in combinations],candidates

    def export(self):
        records=[{k:v for k,v in r.items() if k!='counter'} for r in self.records]
        edges=[]
        speakers=set()
        for row in records:
            edges.append([row['record_id'],'contained_in',row['chunk_id']])
            if row['speaker']:
                # Exact surface, no identity merging/alias equivalence assertion.
                speaker_id='speaker-'+hashlib.sha256(row['speaker'].encode()).hexdigest()[:20]
                speakers.add((speaker_id,row['speaker'])); edges.append([row['record_id'],'uttered_by',speaker_id])
            if row['message_day']:
                edges.append([row['record_id'],'message_dated',row['message_day']])
        edges.extend([cid,'chunk_of',did] for cid,did in self.chunk_doc.items())
        return dict(records=records,speaker_nodes=[dict(id=i,surface=s) for i,s in sorted(speakers)],
            chunk_to_doc=self.chunk_doc,edges=edges,
            interpretation='source_provenance_graph_only; no event identity, fact predicate or entity alignment inferred')
