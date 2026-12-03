import io,json,unittest
from unittest.mock import patch
from types import SimpleNamespace
import urllib.error,urllib.request
import execute_unified_quota as q

class QuotaGuard(unittest.TestCase):
    def test_other_http_error_body_preserved(self):
        raw=b'{"error":"temporary"}'
        error=urllib.error.HTTPError('https://example.invalid',503,'unavailable',{},io.BytesIO(raw))
        class Fake:
            def open(self,*a,**kw):raise error
        with patch.object(q,'REAL_BUILD',return_value=Fake()):
            with self.assertRaises(urllib.error.HTTPError) as caught:q.guarded_build().open(None)
        self.assertEqual(caught.exception.code,503);self.assertEqual(caught.exception.read(),raw)
    def test_daily_quota_journaled_without_changing_http_status(self):
        body=b'{"error":{"message":"You have used up today\'s text quota and are now limited to 1 request every 3 minutes."}}'
        payload={'model':'model','messages':[]};h=q.app.ev.digest(payload);saved=[]
        class Fake:
            def open(self,*a,**kw):raise urllib.error.HTTPError('https://example.invalid',429,'limited',{'Retry-After':'180'},io.BytesIO(body))
        def read(path):
            if path.name=='monitor_state.json':return {'plan':'indexed_initial_plan.json'}
            return dict(status='started',payload_sha256=h,started_utc='2026-10-28T00:00:00Z')
        with patch.object(q,'REAL_BUILD',return_value=Fake()),patch.object(q.app.ev,'read',side_effect=read),patch.object(q.app.ev,'write',side_effect=lambda p,r:saved.append(r)),patch.object(q.app.runner,'config',return_value={}):
            with self.assertRaises(q.DailyQuotaHold):q.guarded_build().open(urllib.request.Request('https://example.invalid',data=json.dumps(payload).encode()))
        self.assertEqual(saved[0]['http_status'],429);self.assertEqual(saved[0]['response_body'],body.decode());self.assertEqual(saved[0]['status'],'failed')

if __name__=='__main__':unittest.main()
