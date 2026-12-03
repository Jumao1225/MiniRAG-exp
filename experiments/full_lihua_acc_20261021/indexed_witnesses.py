"""Exact-source witness IDs for robust review formatting, with strict decoding.

This module makes no requests and changes no verdicts. All witness text is
selected from the original packet by the reviewer, never inferred or paraphrased.
"""
import copy
import json
import re


def catalog(packet):
    entries={}
    groups=[('A',packet['actual_sources']),('R',packet['reference_documents'])]
    if packet.get('actual_graph_context','').strip():
        groups.append(('G',[dict(id='GRAPH',content=packet['actual_graph_context'])]))
    for kind,sources in groups:
        for source in sources:
            sid=str(source['id']);text=source['content'];number=0
            # Keep contiguous original spans, including speaker attribution.
            for line in text.splitlines():
                if not line.strip():continue
                spans=re.split(r'(?<=[.!?])\s+',line) if len(line)>1200 else [line]
                for span in spans:
                    if not span.strip():continue
                    key=f'{kind}:{sid}:{number}'
                    if key in entries:raise ValueError('Duplicate source catalog key')
                    entries[key]=dict(source_id=sid,quote=span,namespace='reference' if kind=='R' else 'actual')
                    number+=1
    return entries


def decode(receipt,job,packet):
    """Validate model-selected IDs and construct ordinary literal quote fields."""
    text=receipt['answer'].strip()
    if text.startswith('```'):text=re.sub(r'^```(?:json)?\s*|\s*```$','',text)
    value=json.loads(text)
    if isinstance(value,list) and len(value)==1 and isinstance(value[0],dict):value=value[0]
    if isinstance(value,dict) and set(value)=={'case'} and isinstance(value['case'],dict):value=value['case']
    if not isinstance(value,dict):raise ValueError('Indexed review must be an object')
    required=['case_id','task_verdict','support_verdict','rationale','reference_issue','confidence',
              'evidence_span_ids','reference_span_ids']
    value=copy.deepcopy(value)
    for key in list(value):
        canonical=key.strip().lower()
        if canonical in required and canonical!=key:
            if canonical in value:raise ValueError('Conflicting indexed field aliases')
            value[canonical]=value.pop(key)
    if any(k not in value for k in required):raise ValueError('Missing indexed review field')
    if value['case_id']!=packet['case_id']:raise ValueError('Indexed review case mismatch')
    if job.get('case_id')!=packet['case_id']:raise ValueError('Indexed job case mismatch')
    entries=catalog(packet)
    converted={k:copy.deepcopy(value[k]) for k in required[:6]}
    for field,target,namespace in [('evidence_span_ids','evidence_quotes','actual'),('reference_span_ids','reference_quotes','reference')]:
        ids=value[field]
        if not isinstance(ids,list) or not all(isinstance(i,str) for i in ids):raise ValueError('Witness IDs must be a list of strings')
        converted[target]=[]
        for span_id in dict.fromkeys(ids):
            if span_id not in entries or entries[span_id]['namespace']!=namespace:
                raise ValueError('Unknown or cross-namespace witness ID: '+span_id)
            converted[target].append({k:entries[span_id][k] for k in ['source_id','quote']})
    converted['source_ids']=list(dict.fromkeys(q['source_id'] for q in converted['evidence_quotes']))
    result=dict(receipt)
    result['answer']=json.dumps(converted,ensure_ascii=False)
    return result


def payload(packet,rubric,model,role,round_no,previous=None):
    import evaluation as ev
    result=ev.review_payload(packet,rubric,model,role,previous)
    instructions=(
        '\nINDEXED WITNESS FORMAT v1, recovery attempt '+str(round_no)+': '
        'Apply the SAME correctness/support rubric above. Only the output quote format changes. '
        'Instead of copying quotes or guessing source IDs, select IDs from witness_catalog. '
        'Return ONE JSON object with exactly: case_id, task_verdict, support_verdict, rationale, '
        'reference_issue, confidence, evidence_span_ids, reference_span_ids. '
        'Evidence IDs must belong to namespace actual; reference IDs must belong to namespace reference. '
        'Use [] if there is no supporting witness. These arrays replace evidence_quotes/reference_quotes '
        'and source_ids in the earlier output-format instruction. The program restores their exact text. '
        'A valid quotation alone does not establish logical support: carefully verify the answer claims, '
        'time, event identity and completion status against the selected source spans. '
        'Do not select reference spans as actual evidence. Do not label unsupported facts fully_supported. '
        'For Single/Multi an insufficient-information answer is not task correct under this protocol. '
        'Keep rationale concise; return no markdown or extra prose.')
    result['messages'][0]['content']+=instructions
    data=json.loads(result['messages'][1]['content'])
    data['witness_catalog']=catalog(packet)
    data['output_constraints']={
        'fully_supported_requires':'At least one logically supporting actual evidence_span_id; a reference span is not retrieved evidence.',
        'non_null_abstention_rule':('For this Single/Multi case, task_verdict=correct together with support_verdict=faithful_abstention is prohibited by the original rubric. Evaluate abstention as abstain, incorrect, partial, or uncertain as appropriate; if the reference itself is questionable, use uncertain and explain reference_issue.'
            if packet.get('evaluation_type')!='Null' else 'For this Null case, justified insufficient-information may be correct + faithful_abstention; never convert it to fully_supported.'),
        'no_fabricated_support':'If no actual source establishes a claim, do not select an unrelated span just to pass a format check.'}
    result['messages'][1]['content']=json.dumps(data,ensure_ascii=False)
    result['max_tokens']=8192
    return result
