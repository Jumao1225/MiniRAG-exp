"""No-network tests of the explicit two-request consent boundary."""
import asyncio
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import approved_probe as probe
import core
from runtime import load_runtime


class Response:
    def __init__(self,text):
        self.text=text
    def __enter__(self):
        return self
    def __exit__(self,*args):
        pass
    def read(self):
        return json.dumps({'choices':[{'message':{'content':self.text},'finish_reason':'stop'}]}).encode()


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='test-probe-',dir=Path(__file__).parent)
        self.patch=patch.object(core,'RUNS',Path(self.temp.name))
        self.patch.start()
        text="Time: 20260408_08:38\nAlice: I am Alice from Hailey's bakery. Your bread has been delivered."
        self.run=core.prepare('case',{probe.APPROVED_CHUNK:{'content':text,'full_doc_id':'doc-test','chunk_order_index':0}},'fixture',probe.APPROVED_MODEL)
        prompts=load_runtime(self.run/'source')['PROMPTS']
        initial=prompts['entity_extraction'].format(tuple_delimiter=prompts['DEFAULT_TUPLE_DELIMITER'],record_delimiter=prompts['DEFAULT_RECORD_DELIMITER'],completion_delimiter=prompts['DEFAULT_COMPLETION_DELIMITER'],entity_types=','.join(prompts['DEFAULT_ENTITY_TYPES']),input_text=text)
        self.preview={'chunk_id':probe.APPROVED_CHUNK,'destination_base_url':probe.APPROVED_BASE,'model':probe.APPROVED_MODEL,'text':text,'initial_prompt':initial,'followup_prompt':prompts['entiti_continue_extraction']}
        core.write_json(self.run/'outbound_preview.json',self.preview)

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_two_calls_are_cached_and_credentials_never_recorded(self):
        calls=[]
        replies=['("entity"<|>"ALICE"<|>"PERSON"<|>"Alice delivers bread.")##("entity"<|>"BAKERY"<|>"ORGANIZATION"<|>"Bakery.")##("relationship"<|>"ALICE"<|>"BAKERY"<|>"Alice works at bakery."<|>"employment"<|>1)<|COMPLETE|>','<|COMPLETE|>']
        class Opener:
            def open(self,req,timeout):
                calls.append(json.loads(req.data))
                return Response(replies[len(calls)-1])
        with patch.object(probe,'settings',return_value={'MODEL_API_KEY':'fixture-secret'}),patch.object(probe.urllib.request,'build_opener',return_value=Opener()):
            result=asyncio.run(probe.probe('case'))
            self.assertEqual(result['calls'],2)
            self.assertEqual(result['entities'],2)
            self.assertEqual(len(calls),2)
            asyncio.run(probe.probe('case'))
            self.assertEqual(len(calls),2)
        ledger=core.read_json(self.run/'approved_probe/requests.json')
        self.assertNotIn('fixture-secret',json.dumps(ledger))
        self.assertEqual(calls[0]['messages'],[{'role':'user','content':self.preview['initial_prompt']}])
        self.assertFalse((self.run/'approved_probe.lock').exists())

    def test_failed_or_uncertain_request_is_never_retried(self):
        calls=[]
        class Opener:
            def open(self,req,timeout):
                calls.append(1)
                raise TimeoutError('private error body must not be saved')
        with patch.object(probe,'settings',return_value={'MODEL_API_KEY':'fixture-secret'}),patch.object(probe.urllib.request,'build_opener',return_value=Opener()):
            with self.assertRaises(RuntimeError):
                asyncio.run(probe.probe('case'))
            with self.assertRaisesRegex(ValueError,'Previous attempt'):
                asyncio.run(probe.probe('case'))
        self.assertEqual(len(calls),1)
        self.assertNotIn('private error', (self.run/'approved_probe/requests.json').read_text(encoding='utf-8'))
        self.assertFalse((self.run/'approved_probe.lock').exists())

    def test_changed_destination_and_redirect_are_refused(self):
        self.preview['destination_base_url']='https://unapproved.example/v1'
        core.write_json(self.run/'outbound_preview.json',self.preview)
        with self.assertRaisesRegex(ValueError,'approved scope'):
            asyncio.run(probe.probe('case'))
        with self.assertRaisesRegex(ValueError,'Redirect refused'):
            probe.NoRedirect().redirect_request(None,None,302,'',{},'https://unapproved.example')

    def test_explicit_supplement_continuation_adds_only_one_request(self):
        calls=[]
        initial='("entity"<|>"ALICE"<|>"PERSON"<|>"Alice.")##("entity"<|>"BAKERY"<|>"ORGANIZATION"<|>"Bakery.")##("relationship"<|>"ALICE"<|>"BAKERY"<|>"Alice works at bakery."<|>"employment"<|>1)<|COMPLETE|>'
        class Opener:
            def open(self,req,timeout):
                calls.append(json.loads(req.data))
                if len(calls)==2:
                    raise TimeoutError()
                return Response(initial if len(calls)==1 else '<|COMPLETE|>')
        with patch.object(probe,'settings',return_value={'MODEL_API_KEY':'fixture-secret'}),patch.object(probe.urllib.request,'build_opener',return_value=Opener()):
            with self.assertRaises(RuntimeError):
                asyncio.run(probe.probe('case'))
            result=asyncio.run(probe.probe('case',resume_supplement=True))
            self.assertEqual(result['http_attempts'],3)
            self.assertEqual(result['new_http_attempts'],1)
            self.assertEqual(calls[1],calls[2])
            again=asyncio.run(probe.probe('case',resume_supplement=True))
            self.assertEqual(again['new_http_attempts'],0)
            self.assertEqual(len(calls),3)


if __name__=='__main__':
    unittest.main()
