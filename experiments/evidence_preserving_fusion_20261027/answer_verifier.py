"""Conservative answer warnings and source-bounded polarity repair proposals.

Standard-library only. No Gold, saved ratings, qid rules or provider imports.
"""
from __future__ import annotations
from datetime import datetime
import re
import unicodedata
from constraint_selector import explicit_dates

VERSION='answer-verifier-v3'


def clean_markdown(text):
    return re.sub(r'[*_`#]','',unicodedata.normalize('NFKC',text))


def polarity(answer):
    text=clean_markdown(answer)
    for line in text.splitlines()[:18]:
        m=re.match(r'^\s*(Yes|No)\b',line,re.I)
        if m:
            return m[1].lower()=='yes'
    return None


def date_target_warning(question,answer,parsed):
    dates=explicit_dates(question)
    observed=explicit_dates(clean_markdown(answer))
    if len(parsed['slots'])!=2 or not dates or not observed or set(dates)&set(observed):
        return None
    return dict(kind='explicit_date_target_not_mentioned',query_dates=dates,answer_dates=observed,
                status='warning_not_error_truth',repairable=False)


def completion_warning(question,answer,source_frames):
    if not re.search(r'\b(?:been|actually) installed\b|installation.{0,30}complet',question,re.I):
        return None
    if any(r['action_family']=='install' and r['status_hint']=='completed' for r in source_frames):
        return None
    excerpts=[]
    for sentence in re.split(r'(?<=[.!?])\s+|\n+',clean_markdown(answer)):
        if re.search(r'\b(?:installed|completed|contractor.{0,20}arrived)\b',sentence,re.I) and not re.search(
                r'\b(?:not|no information|unknown|unclear|scheduled|planned|set for|going to|would|could|whether)\b',sentence,re.I):
            excerpts.append(sentence.strip())
    if not excerpts:
        return None
    return dict(kind='completion_without_direct_completion_witness',answer_excerpts=excerpts,
        source_observed_states=sorted({r['status_hint'] for r in source_frames if r['action_family'] in ('install','operational')}),
        status='absence_of_direct_witness_not_proof_event_did_not_happen',repairable=False)


def condition_warning(question,answer,parsed):
    if len(parsed['slots'])!=2 or parsed.get('requested_relation',parsed['relation']) not in ('before','after'):
        return None
    patterns=[r'\bon (?:his|her|their) own initiative\b',r'\bin the same (?:conversation|discussion|exchange)\b',
              r'\bno instance\b',r'\bnone of them\b',r'\bback-and-forth\b']
    text=clean_markdown(answer); matches=[]
    for pattern in patterns:
        for match in re.finditer(pattern,text,re.I):
            matches.append(text[max(0,match.start()-90):min(len(text),match.end()+110)])
    return dict(kind='possible_extra_event_or_causal_condition',answer_excerpts=matches,
                status='warning_not_error_truth',repairable=False) if matches else None


def morning_warning(answer,actual_sources):
    text=clean_markdown(answer)
    pattern=r'(?:conversation|message).{0,50}\bmorning\b.{0,45}\bsource\s*(\d+)'
    found=[]
    for match in re.finditer(pattern,text,re.I):
        index=int(match[1])
        if index>=len(actual_sources):
            continue
        source=actual_sources[index]
        stamp=re.match(r'^Time:\s*(\d{8})_(\d{2}):(\d{2})',source['content'])
        if stamp and int(stamp[2])>=12:
            found.append(dict(source_id=index,chunk_id=source['chunk_id'],source_timestamp=stamp[0],answer_excerpt=match[0]))
    return dict(kind='source_message_morning_time_conflict',witnesses=found,
                status='message_time_warning_not_general_event_time_check',repairable=False) if found else None


def repair_gate(question,answer,packet,actual_sources):
    relation=packet['context_relations']['G0']
    answer_polarity=polarity(answer)
    if relation['state']!='UNIFORM_COMPATIBLE_MESSAGE_ORDER' or answer_polarity is None:
        return None,None
    expected=relation['possible_relation_values'][0]
    if expected==answer_polarity:
        return None,None
    warning=dict(kind='polarity_conflicts_with_compatible_message_order',answer_polarity=answer_polarity,
        conditional_expected_polarity=expected,conditional_relation=relation,
        status='requires_semantic_source_review',repairable=False)
    blockers=[x for x in packet['unknown_conditions'] if x!='Predicate/object entailment is only checked by limited rules.']
    if blockers:
        warning['repair_blockers']=blockers
        return warning,None
    slots=packet['slots']
    if len(slots)!=2 or any(not s['subject_surface_candidates'] for s in slots):
        warning['repair_blockers']=['Unknown named subject']
        return warning,None
    by_id={s['chunk_id']:(i,s) for i,s in enumerate(actual_sources)}
    persons=set(k for s in slots for k in s['subject_surface_candidates'])
    witnesses=[]
    for options in packet['candidate_observations']:
        visible=[]
        for row in options:
            if row['chunk_id'] not in by_id:
                continue
            index,source=by_id[row['chunk_id']]
            stamp=re.match(r'^Time:\s*(\d{8}_\d{2}:\d{2})',source['content'])
            if (not stamp or stamp[1]!=row['source_timestamp'] or
                    source['content'][row['start']:row['end']]!=row['quote']):
                continue
            present={''.join(re.findall(r'[a-z]+',re.sub(r'([a-z])([A-Z])',r'\1 \2',name).lower()))
                     for name in re.findall(r'^([^:\n]{1,80}):',source['content'],re.M) if name!='Time'}
            if not persons<=present:
                continue
            visible.append(dict(source_id=index,chunk_id=row['chunk_id'],quote=row['quote'],
                speaker=row['speaker'],source_timestamp=row['source_timestamp'],start=row['start'],end=row['end'],
                action_family=row['action_family']))
        if not visible:
            warning['repair_blockers']=['No complete visible source/date/participant witness in original Context']
            return warning,None
        witnesses.append(sorted(visible,key=lambda r:(r['source_timestamp'],r['source_id'],r['start']))[0])
    if len(witnesses)!=2:
        return warning,None
    first,second=witnesses
    requested=packet['requested_relation']
    actual=first['source_timestamp']<second['source_timestamp'] if requested=='before' else first['source_timestamp']>second['source_timestamp']
    if actual!=expected:
        raise ValueError('Chosen source pair contradicts the supposedly uniform order')
    label='Yes' if expected else 'No'
    lines=[label+'. The retrieved messages establish this order:']
    for number,witness in enumerate(witnesses,1):
        display=datetime.strptime(witness['source_timestamp'],'%Y%m%d_%H:%M').strftime('%B %d, %Y at %H:%M')
        lines.append(f'{number}. {witness["speaker"]}, {display}: "{witness["quote"]}" [Source {witness["source_id"]}].')
    chronology='before' if first['source_timestamp']<second['source_timestamp'] else 'after' if first['source_timestamp']>second['source_timestamp'] else 'at the same source time as'
    lines.append(f'The first message was recorded {chronology} the second message.')
    warning['repairable']=True
    proposal=dict(answer='\n\n'.join(lines),witnesses=witnesses,
        rule='uniform_visible_named_message_order_polarity_repair',
        scope='deterministic_postprocessing_of_original_answer_not_new_model_generation',
        semantic_status='candidate_requires_paired_source_review')
    return warning,proposal


def verify_answer(question,answer,packet,actual_sources,source_frames):
    warnings=[]
    temporal,proposal=repair_gate(question,answer,packet,actual_sources)
    if temporal:
        warnings.append(temporal)
    for warning in [date_target_warning(question,answer,packet),completion_warning(question,answer,source_frames),
                    condition_warning(question,answer,packet),morning_warning(answer,actual_sources)]:
        if warning:
            warnings.append(warning)
    return dict(warnings=warnings,proposal=proposal,
        original_polarity=polarity(answer),candidate_answer=proposal['answer'] if proposal else answer,
        changed=proposal is not None,not_flagged_is_not_a_correctness_label=True)
