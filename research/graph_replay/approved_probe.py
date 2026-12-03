"""One explicitly approved chunk, initially TWO attempts, never automatic retry.

No MiniRAG/model imports, embedding, redirects, baseline writes, or key logging.
The allowlist is intentionally specific to the consent granted in this chat.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

from core import ROOT, canonical, digest, extract_chunk, load_run, lock, read_json, validate_pack, write_json
from runtime import load_runtime

APPROVED_BASE = 'https://apihub.agnes-ai.com/v1'
APPROVED_MODEL = 'agnes-2.5-flash'
APPROVED_CHUNK = 'chunk-f57298202266dbfe577b789cecb111a4'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Redirect refused: consent covers only the approved destination.')


def settings():
    wanted = {'MODEL_NAME','MODEL_BASE_URL','MODEL_API_KEY'}
    values = {}
    for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
        key, separator, value = line.partition('=')
        if separator and key.strip() in wanted:
            values[key.strip()] = value.strip().strip('"').strip("'")
    for key in wanted:
        if key in os.environ:
            values[key] = os.environ[key]
    if values.get('MODEL_BASE_URL','').rstrip('/') != APPROVED_BASE or values.get('MODEL_NAME') != APPROVED_MODEL:
        raise ValueError('Configured model/destination differs from explicit approval.')
    if not values.get('MODEL_API_KEY'):
        raise ValueError('Configured API key is missing.')
    return values


async def probe(name, timeout=30, resume_supplement=False):
    run, manifest, chunks = load_run(name)
    preview = read_json(run/'outbound_preview.json')
    if preview.get('destination_base_url') != APPROVED_BASE or preview.get('model') != APPROVED_MODEL or preview.get('chunk_id') != APPROVED_CHUNK:
        raise ValueError('Preview is outside the approved scope.')
    if chunks[APPROVED_CHUNK]['content'] != preview['text'] or manifest['gleaning'] != 1:
        raise ValueError('Chunk content or number of calls changed.')
    env = load_runtime(run/'source')
    prompt = env['PROMPTS']
    actual_prompt = prompt['entity_extraction'].format(
        tuple_delimiter=prompt['DEFAULT_TUPLE_DELIMITER'], record_delimiter=prompt['DEFAULT_RECORD_DELIMITER'],
        completion_delimiter=prompt['DEFAULT_COMPLETION_DELIMITER'], entity_types=','.join(prompt['DEFAULT_ENTITY_TYPES']),
        input_text=chunks[APPROVED_CHUNK]['content'])
    if actual_prompt != preview['initial_prompt'] or prompt['entiti_continue_extraction'] != preview['followup_prompt']:
        raise ValueError('Frozen prompts do not match approved preview.')
    config = settings()
    target = run/'approved_probe'
    target.mkdir(exist_ok=True)
    ledger_path = target/'requests.json'
    opener = urllib.request.build_opener(NoRedirect())
    ledger = read_json(ledger_path) if ledger_path.exists() else {'destination':APPROVED_BASE,
        'model':APPROVED_MODEL,'chunk_id':APPROVED_CHUNK,'preview_sha256':digest(canonical(preview)),
        'max_http_attempts':2,'requests':[]}
    if ledger['preview_sha256'] != digest(canonical(preview)):
        raise ValueError('Approval preview changed.')
    attempts_before=len(ledger['requests'])
    if resume_supplement and (attempts_before not in [2,3] or ledger['requests'][0]['status']!='returned' or ledger['requests'][1]['status']!='failed' or ledger['requests'][1]['turn']!=1):
        raise ValueError('Supplement continuation requires the initial successful reply and failed supplement.')

    def request(payload, index):
        data = canonical(payload).encode('utf-8')
        req = urllib.request.Request(APPROVED_BASE+'/chat/completions',data=data,
            headers={'Content-Type':'application/json','Authorization':'Bearer '+config['MODEL_API_KEY']},method='POST')
        try:
            with opener.open(req,timeout=timeout) as response:
                raw=response.read().decode('utf-8')
            value=json.loads(raw)
            content=value['choices'][0]['message']['content']
            if not isinstance(content,str):
                raise ValueError('Response content is not text.')
            # Preserve response content and stop reason; no request credentials.
            ledger['requests'][index].update({'status':'returned','content':content,
                'finish_reason':value['choices'][0].get('finish_reason'),'usage':value.get('usage')})
            write_json(ledger_path,ledger)
            return content
        except Exception as exc:
            # Do not serialize exception bodies/headers or authentication values.
            ledger['requests'][index].update({'status':'failed','error_type':type(exc).__name__,
                'http_status':getattr(exc,'code',None)})
            write_json(ledger_path,ledger)
            raise RuntimeError(f'Approved request failed ({type(exc).__name__}); no automatic retry.') from None

    async def provider(cid, turn, text, history):
        if cid != APPROVED_CHUNK or turn not in [0,1]:
            raise ValueError('Chunk or call count exceeds approval.')
        if turn == 0 and (text != preview['initial_prompt'] or history):
            raise ValueError('First message differs from approval.')
        if turn == 1:
            first = ledger['requests'][0]
            expected=[{'role':'user','content':preview['initial_prompt']},
                      {'role':'assistant','content':first.get('content')}]
            if text != preview['followup_prompt'] or history != expected:
                raise ValueError('Follow-up contains unapproved input.')
        # Reuse completed replies on resume. A failed/uncertain attempt is never
        # retried, since the remote service may already have received it.
        previous_turns=[r for r in ledger['requests'] if r['turn']==turn]
        if previous_turns:
            previous=previous_turns[-1]
            if previous['status']=='returned':
                return previous['content']
            if not (resume_supplement and turn==1 and len(ledger['requests'])==2):
                raise ValueError('Previous attempt failed or is uncertain; additional approval is required to retry.')
        if len(ledger['requests'])>=(3 if resume_supplement else 2):
            raise ValueError('Approved HTTP attempt limit reached.')
        messages=history+[{'role':'user','content':text}]
        payload={'model':APPROVED_MODEL,'messages':messages}
        index=len(ledger['requests'])
        if resume_supplement and digest(canonical(payload))!=ledger['requests'][1]['payload_sha256']:
            raise ValueError('Continued supplement differs from the already approved payload.')
        ledger['requests'].append({'turn':turn,'status':'started','started_at_utc':datetime.now(timezone.utc).isoformat(),
            'payload_sha256':digest(canonical(payload)),'message_characters':sum(len(m['content']) for m in messages)})
        if resume_supplement:
            ledger['additional_approval']={'user_instruction':'continue after the failed supplement',
                'scope':'one identical supplement request only','max_additional_http_attempts':1,
                'total_attempt_limit':3}
            ledger['requests'][-1]['continuation']='User instructed continuation after failed supplement; one extra request only.'
        write_json(ledger_path,ledger)
        return await asyncio.to_thread(request,payload,index)

    with lock(run,'approved_probe'):
        pack=await extract_chunk(env,APPROVED_CHUNK,chunks[APPROVED_CHUNK],manifest,provider)
        validate_pack(pack,APPROVED_CHUNK,chunks[APPROVED_CHUNK],manifest)
        write_json(target/'extraction_pack.json',pack)
        summary={'chunk_id':APPROVED_CHUNK,'http_attempts':len(ledger['requests']),
            'new_http_attempts':len(ledger['requests'])-attempts_before,
            'entities':len(pack['entities']),'relations':len(pack['relations']),'calls':len(pack['calls']),
            'finish_reasons':[r.get('finish_reason') for r in ledger['requests']],
            'scope':'Approved single-chunk connectivity/recording test only; no benchmark result.',
            'written_to_common_tape':False}
        write_json(target/'summary.json',summary)
        return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',default='lihua-comparison-v1')
    parser.add_argument('--timeout',type=float,default=30)
    parser.add_argument('--resume-supplement',action='store_true',help='Only after user authorizes continuation: one extra request for the failed supplement, reusing initial reply.')
    args=parser.parse_args()
    try:
        print(json.dumps(asyncio.run(probe(args.run,args.timeout,args.resume_supplement)),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError) as exc:
        print(f'ERROR: {exc}')
        raise SystemExit(2)
