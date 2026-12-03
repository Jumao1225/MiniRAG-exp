import tempfile,unittest
from pathlib import Path
import execute_unified as runtime

class Runtime(unittest.TestCase):
    def make(self,status='failed',finish='length'):
        run=Path(tempfile.mkdtemp(prefix='runtime_test_',dir=runtime.study.BASE/'runs'))
        self.addCleanup(self.clean,run)
        payload=dict(model='test-model',max_tokens=8192,messages=[dict(role='user',content='unchanged source packet')])
        job=dict(case_id='case',reviewer='A',kind='scope_initial_A',prospective_initial=True,response_subdir='indexed_reviews',payload=payload,payload_sha256='initial')
        runtime.app.ev.write(run/'review_repair_index.json',{'original':[job]})
        runtime.app.ev.write(run/'attempts/indexed_initial_plan/initial.json',dict(status=status,finish_reason=finish))
        return run,job
    @staticmethod
    def clean(run):
        assert run.resolve().is_relative_to((runtime.study.BASE/'runs').resolve()) and run.name.startswith('runtime_test_')
        for p in sorted(run.rglob('*'),key=lambda p:len(p.parts),reverse=True):
            if p.is_file():p.unlink()
            elif p.is_dir():p.rmdir()
        run.rmdir()
    def test_definite_length_keeps_prompt_and_changes_only_cap(self):
        run,job=self.make();runtime.initial_length_recovery(run)
        history=runtime.app.ev.read(run/'review_repair_index.json')['original'];self.assertEqual(len(history),2)
        expected=dict(job['payload'],max_tokens=16384);self.assertEqual(history[-1]['payload'],expected)
        self.assertEqual(history[-1]['indexed_recovery_round'],2)
    def test_uncertain_status_not_reissued_as_format_repair(self):
        run,_=self.make(status='started');runtime.initial_length_recovery(run)
        self.assertEqual(len(runtime.app.ev.read(run/'review_repair_index.json')['original']),1)
    def test_valid_receipt_not_replaced(self):
        run,_=self.make();runtime.app.ev.write(run/'indexed_reviews/initial.json',dict(status='returned'))
        runtime.initial_length_recovery(run)
        self.assertEqual(len(runtime.app.ev.read(run/'review_repair_index.json')['original']),1)

if __name__=='__main__':unittest.main()
