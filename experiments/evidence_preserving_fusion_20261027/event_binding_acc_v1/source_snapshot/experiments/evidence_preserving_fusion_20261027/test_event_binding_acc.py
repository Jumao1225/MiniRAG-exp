"""Offline safety checks for incremental full-data accounting and cache reuse."""
import json
from pathlib import Path
import tempfile
import unittest
import run_event_binding_acc as app


class AccountingTests(unittest.TestCase):
    def test_reuse_never_overwrites_different_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'source';dst=Path(folder)/'target'
            src.write_text('original');dst.write_text('changed')
            with self.assertRaisesRegex(ValueError,'Existing copy differs'):
                app.copy_exact(src,dst)
            self.assertEqual(dst.read_text(),'changed')

    def test_incomplete_results_do_not_publish_final_scores(self):
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder)
            app.ev.write(run/'queries.json',[{'id':str(i)} for i in range(637)])
            result={'status':'INCOMPLETE','rows':[],
                'groups':{'all':{m:{'resolved':636} for m in app.METHODS}}}
            self.assertFalse(app.publish(run,result))
            self.assertIsNone(app.ev.read(run/'full637_acc.json')['final_scores'])

    def test_complete_flag_cannot_hide_missing_question(self):
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder)
            app.ev.write(run/'queries.json',[{'id':str(i)} for i in range(637)])
            rows=[{'query_id':str(i),'method':m,'generation_returned':True,'rating':{'rating':{}}}
                for i in range(636) for m in app.METHODS]
            result={'status':'COMPLETE_PROVISIONAL','rows':rows,
                'groups':{'all':{m:{'resolved':636} for m in app.METHODS}}}
            self.assertFalse(app.publish(run,result))
            self.assertIsNone(app.ev.read(run/'full637_acc.json')['final_scores'])

    def test_frozen_context_mutation_stops_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder);context=run/'context.json';context.write_text('sealed')
            app.ev.write(run/'protocol.json',{'methods':list(app.METHODS),
                'model':app.runner.MODEL,'provider':app.runner.PROVIDER,'protected_inputs':{}})
            app.ev.write(run/'generation_plan.json',{'context_sha256':{'context.json':app.runner.sha(context)}})
            context.write_text('modified')
            with self.assertRaisesRegex(ValueError,'Frozen context changed'):
                app.protocol(run)


if __name__=='__main__':unittest.main()
