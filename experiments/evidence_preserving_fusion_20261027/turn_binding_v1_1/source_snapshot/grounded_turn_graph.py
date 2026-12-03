"""Label-free exact-span dialogue graph and equally informed text indexes.

Adjacency is not semantic coreference. Lexical cues do not certify event state.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import datetime,timedelta
import hashlib,math,re,unicodedata

POLICY=dict(version='turn-binding-v1',max_records=3,max_quote_chars=900,
    semantic_event_merge=False,event_state_inference=False,same_selected_chunks=True,
    actor_required=True,yesno_and_when_queries='unchanged',aggregate_prefix='replace_with_grounded_view',
    scoring='BM25(window)+0.35*BM25(adjacent_question)+speech_cue+1/(10+CE_chunk_rank)',
    selection_scope='current selected raw chunks only; exact header-to-quote coverage required',
    unknown_speaker='no asserted speaker link',object_binding='nearest literal quote context, not semantic truth')
STOP=set('a an the what which who where does do did is are was were have has had to of in on at for by with and or it its his her their this that how about according say says think thinks suggest suggests plan plans want wants'.split())
NAME=re.compile(r'^[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ]*(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)*(?: [A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ]*(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)*){0,3}$')
STAMP=re.compile(r'^Time:\s*(\d{8}_\d{2}:\d{2})')


def ident(kind,*parts):return kind+'-'+hashlib.sha256(repr(parts).encode('utf-8')).hexdigest()[:24]
def key(s):return ''.join(c.casefold() for c in unicodedata.normalize('NFKC',s) if c.isalnum())
def words(s):
    s=re.sub(r'([a-z])([A-Z])',r'\1 \2',s)
    return re.findall(r'[a-z0-9]+',s.casefold())


def header_chain(line):
    """Only capitalized name-shaped headers; prose and Markdown lists stay prose."""
    offset=len(line)-len(line.lstrip(' \t'));names=[]
    while True:
        m=re.match(r'([^:\n]{1,64}):[ \t]*',line[offset:])
        if not m or not NAME.fullmatch(m[1]) or m[1]=='Time':break
        names.append(m[1]);offset+=m.end()
    return names,offset


def inventory(docs):
    counts=Counter();first=set()
    for doc in docs.values():
        found_first=False
        for line in doc['content'].splitlines():
            names,_=header_chain(line)
            for name in names:counts[name]+=1
            if names and not found_first:first.add(names[0]);found_first=True
    # Shape alone is not identity. Rare noninitial plausible headers remain unknown.
    return {n for n,c in counts.items() if c>=2 or n in first}


def parse_turns(doc_id,text,known):
    stamp=STAMP.match(text);timestamp=stamp[1] if stamp else None
    turns=[];current=None;offset=0
    def finish(end):
        nonlocal current
        if current is None:return
        start=current['start'];raw=text[start:end]
        b=current['header_end'];body=text[b:end]
        body_start=b+len(body)-len(body.lstrip());body_end=end-(len(body)-len(body.rstrip()))
        current.update(end=end,raw_quote=raw,body_start=body_start,body_end=max(body_start,body_end),
            body=text[body_start:max(body_start,body_end)],utterance_time=timestamp,
            time_basis='document_message_timestamp',event_time=None,event_state='unknown')
        turns.append(current);current=None
    for line in text.splitlines(keepends=True):
        names,head_end=header_chain(line.rstrip('\r\n'))
        if names:
            finish(offset);unique=list(dict.fromkeys(names));canonical={key(n) for n in unique}
            status='ambiguous' if len(canonical)>1 else ('confirmed_raw_header' if all(n in known for n in unique) else 'unknown_header')
            current=dict(id=ident('turn',doc_id,offset),doc_id=doc_id,start=offset,header_end=offset+head_end,
                position=len(turns),speaker_candidates=unique,speaker_status=status,
                speaker=unique[0] if status=='confirmed_raw_header' else None,
                speaker_key=next(iter(canonical)) if status=='confirmed_raw_header' else None,
                repeated_prefix=len(names)>len(unique),prefix_names=names)
        elif current is None and line.strip() and not STAMP.match(line):
            current=dict(id=ident('turn',doc_id,offset),doc_id=doc_id,start=offset,header_end=offset,
                position=len(turns),speaker_candidates=[],speaker_status='unattributed',speaker=None,speaker_key=None,
                repeated_prefix=False,prefix_names=[])
        offset+=len(line)
    finish(len(text))
    for i,t in enumerate(turns):t['previous_turn_id']=turns[i-1]['id'] if i else None
    return turns


def sentence_spans(turn,text):
    """Heuristic sentence windows, not a syntactic predicate/object parser."""
    body=turn['body'];cuts=[0]+[m.end() for m in re.finditer(r'(?<=[.!?])\s+(?=[A-Z“"\'])',body)]+[len(body)]
    result=[]
    for a,b in zip(cuts,cuts[1:]):
        segment=body[a:b];a+=len(segment)-len(segment.lstrip());b-=len(segment)-len(segment.rstrip())
        if a>=b:continue
        start=turn['body_start']+a;end=turn['body_start']+b;quote=text[start:end]
        result.append(dict(id=ident('clause',turn['id'],start,end),turn_id=turn['id'],doc_id=turn['doc_id'],
            start=start,end=end,raw_quote=quote,speaker=turn['speaker'],speaker_key=turn['speaker_key'],
            speaker_status=turn['speaker_status'],quoted_surfaces=re.findall(r'["“]([^"”\n]{2,100})["”]',quote),
            event_instance_id=None,event_state='unknown',utterance_time=turn['utterance_time'],event_time=None,
            lexical_cues=[label for label,pattern in [('planned_install',r'\b(?:coming to|will|going to)\b.*\binstall'),
                ('working_observation',r'\bworking (?:great|well)\b'),('purchase_word',r'\b(?:bought|purchased)\b'),
                ('planting_word',r'\bplanted\b')] if re.search(pattern,quote,re.I)]))
    return result


def align_chunk(cid,chunk,document):
    raw=chunk['content'];left=len(raw)-len(raw.lstrip('\ufffd'));right=len(raw.rstrip('\ufffd'))
    clean=raw[left:right];start=document.find(clean) if clean else -1
    if start<0:return dict(chunk_id=cid,doc_id=chunk['full_doc_id'],status='unaligned',segments=[])
    if document.find(clean,start+1)>=0:return dict(chunk_id=cid,doc_id=chunk['full_doc_id'],status='ambiguous_match',segments=[])
    status='exact' if left==0 and right==len(raw) else 'exact_interior_with_unmapped_replacement_boundary'
    return dict(chunk_id=cid,doc_id=chunk['full_doc_id'],status=status,unmapped_prefix=raw[:left],unmapped_suffix=raw[right:],
        segments=[dict(doc_start=start,doc_end=start+len(clean),chunk_start=left,chunk_end=right)])


def cover(segments,start,end):
    """Greedy exact interval cover. Never use a header located outside allowed chunks."""
    position=start;chosen=[]
    while position<end:
        available=[x for x in segments if x['start']<=position<x['end']]
        if not available:return None
        best=min(available,key=lambda x:(-x['end'],x['chunk_id']))
        chosen.append(best['chunk_id']);position=best['end']
    return list(dict.fromkeys(chosen))


class TurnGraph:
    def __init__(self,docs,chunks):
        self.docs=docs;self.chunks=chunks;self.known=inventory(docs)
        self.turns={};self.clauses={};self.turn_clauses=defaultdict(list);self.speaker_turns=defaultdict(list)
        self.flat_speakers=defaultdict(list);self.doc_segments=defaultdict(list);self.edges=[];self.alignments={}
        for cid,c in sorted(chunks.items()):
            aligned=align_chunk(cid,c,docs[c['full_doc_id']]['content']);self.alignments[cid]=aligned
            for s in aligned['segments']:
                self.doc_segments[c['full_doc_id']].append(dict(chunk_id=cid,start=s['doc_start'],end=s['doc_end']))
                self.edges.append((cid,c['full_doc_id'],'EXACT_SEGMENT_IN'))
        for did,doc in sorted(docs.items()):
            for t in parse_turns(did,doc['content'],self.known):
                self.turns[t['id']]=t;self.edges.append((t['id'],did,'IN_DOCUMENT'))
                if t['speaker_key']:
                    self.speaker_turns[t['speaker_key']].append(t['id']);self.edges.append((t['id'],'surface:'+t['speaker_key'],'SAID_BY_RAW_HEADER'))
                if t['previous_turn_id']:self.edges.append((t['id'],t['previous_turn_id'],'PREVIOUS_TURN_NOT_COREFERENCE'))
                previous=None
                for c in sentence_spans(t,doc['content']):
                    self.clauses[c['id']]=c;self.turn_clauses[t['id']].append(c['id'])
                    self.flat_speakers[c['speaker_key']].append(c['id']);self.edges.append((c['id'],t['id'],'IN_TURN'))
                    for span in self.doc_segments[did]:
                        if span['start']<c['end'] and c['start']<span['end']:
                            relation='CLAUSE_TEXT_IN_CHUNK' if span['start']<=c['start'] and c['end']<=span['end'] else 'PARTIAL_RAW_SPAN_OVERLAP'
                            self.edges.append((c['id'],span['chunk_id'],relation))
                    if previous:self.edges.append((c['id'],previous,'PREVIOUS_SENTENCE'))
                    previous=c['id']
        self.tokens={cid:Counter(words(c['raw_quote'])) for cid,c in self.clauses.items()}
        self.df=Counter(w for v in self.tokens.values() for w in v);self.avg_length=sum(sum(v.values()) for v in self.tokens.values())/max(1,len(self.tokens))
        self.actor_patterns={}
        for n in sorted(self.known,key=lambda n:(-len(n),n)):
            parts=words(n)
            if parts:self.actor_patterns[n]=re.compile(r'(?<![A-Za-z])'+r'[\s-]*'.join(map(re.escape,parts))+r'(?![A-Za-z])',re.I)

    def query(self,question):
        if not re.match(r'^\s*(?:What|Which|Who|Where)\b',question,re.I):return dict(enabled=False,reason='not_single_fact_role_question')
        found=[]
        for surface,pattern in self.actor_patterns.items():
            for m in pattern.finditer(question):
                left=question[:m.start()];right=question[m.end():]
                if re.search(r'\b(?:does|did|will|can|would|according to)\s*$',left,re.I) or (re.search(r'\b(?:is|are)\s*$',left,re.I) and re.match(r"[’']s\b",right)):
                    found.append((key(surface),m.span()))
        actors={x[0] for x in found}
        if len(actors)!=1:return dict(enabled=False,reason='no_unique_explicit_speaker',actor_candidates=sorted(actors))
        actor=next(iter(actors));query_words=set(words(question))-STOP
        for surface in self.known:
            if key(surface)==actor:query_words-=set(words(surface))
        if not query_words:return dict(enabled=False,reason='no_informative_terms')
        return dict(enabled=True,actor_key=actor,terms=sorted(query_words),reason='explicit_raw_speaker_query',
            preference=bool(re.search(r'\b(?:favorite|prefer)\b',question,re.I)),
            proposal=bool(re.search(r'\b(?:suggest|recommend|propose)\b',question,re.I)))

    def candidate_ids(self,actor,mode):
        if mode=='scan':return [cid for cid,c in self.clauses.items() if c['speaker_key']==actor]
        if mode=='flat_index':return list(self.flat_speakers.get(actor,[]))
        if mode=='graph':return [cid for tid in self.speaker_turns.get(actor,[]) for cid in self.turn_clauses[tid]]
        raise ValueError(mode)

    def bm25(self,text,query):
        counts=Counter(words(text));length=sum(counts.values());score=0.0;n=max(1,len(self.tokens))
        for word in query:
            tf=counts[word]
            if not tf:continue
            idf=math.log(1+(n-self.df[word]+0.5)/(self.df[word]+0.5))
            score+=idf*tf*2.2/(tf+1.2*(0.25+0.75*length/self.avg_length))
        return score

    def retrieve(self,question,allowed_chunks,scores,mode='graph',limit=3):
        constraint=self.query(question)
        if not constraint['enabled']:return [],constraint
        allowed=set(allowed_chunks);ce_order={cid:i+1 for i,cid in enumerate(sorted(allowed,key=lambda c:(-scores.get(c,-1e9),c)))}
        spans={did:[s for s in values if s['chunk_id'] in allowed] for did,values in self.doc_segments.items()}
        candidates=[]
        for cid in self.candidate_ids(constraint['actor_key'],mode):
            c=self.clauses[cid]
            if not spans.get(c['doc_id']):continue
            t=self.turns[c['turn_id']];siblings=self.turn_clauses[t['id']];index=siblings.index(cid)
            a=c['start'];z=c['end']
            if not c['quoted_surfaces'] and index:
                prev=self.clauses[siblings[index-1]]
                if prev['quoted_surfaces']:a=prev['start']
            if index+1<len(siblings):
                after=self.clauses[siblings[index+1]]
                if re.match(r'^(?:Plus|And|It|This|That|His|Her)\b',after['raw_quote']) and after['end']-a<=POLICY['max_quote_chars']:z=after['end']
            quote=self.docs[c['doc_id']]['content'][a:z]
            if len(quote)>POLICY['max_quote_chars']:continue
            needed=cover(spans[c['doc_id']],t['start'],z)
            if needed is None:continue
            previous=self.turns.get(t['previous_turn_id']);adjacent='';adjacent_ids=[]
            if previous and '?' in previous['body'] and len(previous['body'])<=POLICY['max_quote_chars'] and previous['speaker_key']!=t['speaker_key']:
                supporting=cover(spans[c['doc_id']],previous['start'],z)
                if supporting is not None:
                    adjacent=previous['body'];adjacent_ids=supporting
            own=self.bm25(quote,constraint['terms']);prior=self.bm25(adjacent,constraint['terms']) if adjacent else 0
            if own<=0 and prior<=0:continue
            cue=0.0
            if constraint['preference'] and re.search(r'\b(?:favorite|fave|prefer|really like|love)\b',quote,re.I):cue+=1
            if constraint['proposal'] and re.search(r"\b(?:suggest|recommend|how about|maybe|thinking|let.s)\b",quote,re.I):cue+=1
            time_header=STAMP.match(self.docs[c['doc_id']]['content'])
            time_ids=cover(spans[c['doc_id']],0,time_header.end()) if time_header else None
            required=list(dict.fromkeys(needed+adjacent_ids+(time_ids or [])));rank=min(ce_order[x] for x in required)
            score=own+0.35*prior+cue+1/(10+rank)
            candidates.append(dict(clause_id=cid,turn_id=t['id'],doc_id=c['doc_id'],speaker=t['speaker'],
                speaker_status=t['speaker_status'],start=a,end=z,quote=quote,header_start=t['start'],header_end=t['header_end'],
                required_chunk_ids=required,adjacent_question_turn_id=previous['id'] if adjacent else None,
                adjacent_question_quote=adjacent or None,
                utterance_time=t['utterance_time'] if time_ids else None,document_time_visible=bool(time_ids),event_time=None,event_state='unknown',
                binding_status='raw_speaker_verified_semantic_object_and_event_unverified',score=score,
                components=dict(bm25=own,adjacent_question=prior,speech_cue=cue,ce_rank=rank)))
        candidates.sort(key=lambda x:(-x['score'],x['clause_id']))
        selected=[];used=set()
        for candidate in candidates:
            if candidate['turn_id'] in used:continue
            selected.append(candidate);used.add(candidate['turn_id'])
            if len(selected)==limit:break
        return selected,constraint

    def export(self):
        return dict(policy=POLICY,speaker_inventory=sorted(self.known),turns=self.turns,clauses=self.clauses,
            alignments=self.alignments,edges=self.edges,semantic_coreference_edges=0,event_identity_edges=0)


def compare_time_bounds(left,right,relation,threshold_seconds=0,required_basis='message'):
    for endpoint in [left,right]:
        if not endpoint.get('identity_confirmed') or endpoint.get('basis')!=required_basis:
            return dict(decision=None,reason='event_identity_or_time_basis_unconfirmed')
        if endpoint.get('lower') is None or endpoint.get('upper') is None:return dict(decision=None,reason='unknown_time_bound')
        if endpoint['upper']<endpoint['lower']:return dict(decision=None,reason='invalid_time_bound')
    lo=(right['lower']-left['upper']).total_seconds();hi=(right['upper']-left['lower']).total_seconds()
    if relation=='before':decision=True if lo>0 else (False if hi<=0 else None)
    elif relation=='gap_more_than':decision=True if lo>threshold_seconds else (False if hi<=threshold_seconds else None)
    else:raise ValueError(relation)
    return dict(decision=decision,difference_lower_seconds=lo,difference_upper_seconds=hi,
        reason='confirmed_bounds' if decision is not None else 'bounds_overlap_decision_threshold')


def relative_calendar(anchor,expression):
    offsets={'yesterday':-1,'tomorrow':1,'the day after tomorrow':2,'day after tomorrow':2}
    if expression.casefold() in offsets:return dict(value=(anchor+timedelta(days=offsets[expression.casefold()])).date().isoformat(),occurrence_confirmed=False)
    m=re.fullmatch(r'this (Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)',expression,re.I)
    if m:
        target=['monday','tuesday','wednesday','thursday','friday','saturday','sunday'].index(m[1].casefold());delta=target-anchor.weekday()
        if delta<0:return dict(value=None,occurrence_confirmed=False,reason='this_weekday_already_passed_ambiguous')
        return dict(value=(anchor+timedelta(days=delta)).date().isoformat(),occurrence_confirmed=False)
    return dict(value=None,occurrence_confirmed=False,reason='unsupported_relative_expression')
