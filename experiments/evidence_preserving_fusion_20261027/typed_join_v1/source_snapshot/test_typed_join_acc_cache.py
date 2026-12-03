"""Valid-only rating memoization must never hide later repairs or mutate grades."""
import unittest
from unittest.mock import patch
import typed_join_acc as module


class CacheTests(unittest.TestCase):
    def exercise(self,values):
        app=module.app;calls=[]
        def loader(*args):
            calls.append(1);value=values.pop(0)
            if isinstance(value,Exception):raise value
            return value
        def install():app.ev.load_rating=loader
        patches=[patch.object(module,'PARENTS',[]),patch.object(app.indexed,'install_decoder',install),
            patch.object(app.ev,'load_rating',loader),patch.object(app.ev,'token_estimate',app.ev.token_estimate)]
        for p in patches:p.start();self.addCleanup(p.stop)
        module.configure();app.indexed.install_decoder()
        return app.ev.load_rating,calls

    def test_missing_rating_is_not_cached_and_valid_result_is_copied(self):
        load,calls=self.exercise([None,{'task_verdict':'incorrect'}])
        job={'payload_sha256':'request'};packet={'case_id':'one'}
        self.assertIsNone(load('run',job,packet))
        result=load('run',job,packet);result['task_verdict']='changed'
        self.assertEqual(load('run',job,packet),{'task_verdict':'incorrect'})
        self.assertEqual(len(calls),2)

    def test_invalid_rating_is_not_cached_and_packet_identity_is_bound(self):
        load,calls=self.exercise([ValueError('invalid witness'),{'task_verdict':'abstain'},{'task_verdict':'uncertain'}])
        job={'payload_sha256':'request'}
        with self.assertRaises(ValueError):load('run',job,{'case_id':'one'})
        self.assertEqual(load('run',job,{'case_id':'one'})['task_verdict'],'abstain')
        self.assertEqual(load('run',job,{'case_id':'two'})['task_verdict'],'uncertain')
        self.assertEqual(len(calls),3)


if __name__=='__main__':unittest.main()
