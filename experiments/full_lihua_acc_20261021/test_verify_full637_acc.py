import unittest
import verify_full637_acc as verifier


class VerificationTests(unittest.TestCase):
    def test_unique_full_scope_required(self):
        queries=[dict(id=str(i)) for i in range(637)]
        jobs=[dict(query_id=q['id'],method=m) for q in queries for m in verifier.METHODS]
        self.assertEqual(len(verifier.check_scope(queries,jobs)),1274)
        for invalid in [jobs[:-1],jobs[:-1]+[jobs[0]],jobs+[jobs[0]]]:
            with self.assertRaises(ValueError):verifier.check_scope(queries,invalid)

    def test_acc_support_and_joint_use_distinct_numerators(self):
        rows=[dict(task_verdict='correct',support_verdict='faithful_abstention'),dict(task_verdict='incorrect',support_verdict='fully_supported'),dict(task_verdict='correct',support_verdict='fully_supported'),dict(task_verdict='uncertain',support_verdict='unsupported')]
        result=verifier.metrics(rows)
        self.assertEqual((result['n'],result['correct'],result['fully_supported'],result['joint']),(4,2,2,1))
        self.assertEqual((result['acc'],result['fully_supported_rate'],result['joint_rate']),(0.5,0.5,0.25))

if __name__=='__main__':unittest.main()
