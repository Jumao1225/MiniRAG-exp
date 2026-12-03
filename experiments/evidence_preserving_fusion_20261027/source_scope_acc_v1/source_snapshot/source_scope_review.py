"""Fresh, method-masked review namespace and prospective indexed output schema."""
import json
import run_event_binding_acc as app

ROUND='source-scope-v1-prospective-paired-20261027'
BASE_INDEXED_PAYLOAD=app.indexed.iw.payload


def fresh_packet(packet):
    body={k:v for k,v in packet.items() if k!='case_id'}
    if ROUND not in body.get('caution',''):
        body['caution']=body.get('caution','')+' Prospective evaluation round '+ROUND+'. Apply the unchanged rubric; judge without previous ratings.'
    case=app.ev.digest(['full-lihua-source-review-v2-null-protocol',body])[:24]
    return {'case_id':case,**body}


def schema_payload(packet,rubric,model,role,round_no,previous=None):
    result=BASE_INDEXED_PAYLOAD(packet,rubric,model,role,round_no,previous)
    catalog=app.indexed.iw.catalog(packet)
    actual=[k for k,v in catalog.items() if v['namespace']=='actual']
    reference=[k for k,v in catalog.items() if v['namespace']=='reference']
    fields=dict(case_id={'const':packet['case_id']},task_verdict={'enum':sorted(app.ev.TASK)},
        support_verdict={'enum':sorted(app.ev.SUPPORT)},rationale={'type':'string','minLength':1},
        reference_issue={'type':['string','null']},confidence={'type':['string','number','null']})
    for name,ids in [('evidence_span_ids',actual),('reference_span_ids',reference)]:
        fields[name]=dict(type='array',uniqueItems=True,items={'enum':ids} if ids else {'type':'string'})
        if not ids:fields[name]['maxItems']=0
    schema=dict(type='object',additionalProperties=False,required=list(fields),properties=fields,
        allOf=[{'if':{'properties':{'support_verdict':{'const':'fully_supported'}}},
                'then':{'properties':{'evidence_span_ids':{'minItems':1}}}}])
    if packet.get('evaluation_type')!='Null':
        schema['allOf'].append({'if':{'properties':{'support_verdict':{'const':'faithful_abstention'}}},
            'then':{'properties':{'task_verdict':{'enum':sorted(app.ev.TASK-{'correct'})}}}})
    data=json.loads(result['messages'][1]['content']);data['prospectively_registered_output_schema']=schema
    result['messages'][1]['content']=json.dumps(data,ensure_ascii=False)
    result['messages'][0]['content']+='\nPROSPECTIVE OUTPUT FORMAT: select exact enumerated source span IDs. The schema expresses the existing rubric; it supplies no verdict. Do not abbreviate IDs. Return all required fields in one JSON object.'
    result['max_tokens']=8192
    return result
