import tempfile
import unittest
from pathlib import Path
from pearl_hunter_events import events,poll,CANDIDATE,CONTROLLER


def row(unit,msg,stamp=101,inv='a'*32):
    return dict(_SYSTEMD_UNIT=unit,_SYSTEMD_INVOCATION_ID=inv,MESSAGE=msg,__REALTIME_TIMESTAMP=str(stamp*1000000))

class EventTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'events.db'; self.out=[]
    def test_share_binary_and_dedup(self):
        msg=list(b'[pearlhash] \x1b[32mGPU 0 Share accepted\x1b[0m (77 ms)')
        r=events([row(CANDIDATE,msg),row(CANDIDATE,msg,102)],100,105)
        self.assertEqual(len(r),1); self.assertIn('принятая шара',r[0][2])
    def test_no_false_success(self):
        rows=[row(CANDIDATE,'[pearlhash] GPU 0 Share rejected (1 ms)'),row(CONTROLLER,'{"controller":"waiting_random"}'),row(CONTROLLER,'{"controller":"pool_recovered"}',99),row(CONTROLLER,'{"controller":"pool_recovered"}',106),row('other.service','{"controller":"pool_recovered"}'),row(CONTROLLER,'{"controller":"pool_recovered"}',101,'bad')]
        self.assertEqual(events(rows,100,105),[])
    def test_return_and_failure(self):
        r=events([row(CONTROLLER,'{"controller":"recovery_unconfirmed"}',102),row(CONTROLLER,'{"controller":"pool_recovered"}',103,'b'*32)],100,105)
        self.assertEqual(len(r),2); self.assertIn('заблокирован',r[0][2]); self.assertIn('Peryn',r[1][2])
    def test_persist_and_skip_old(self):
        rows=[row(CANDIDATE,'[pearlhash] GPU 0 Share accepted (1 ms)',99),row(CONTROLLER,'{"controller":"pool_recovered"}',101)]
        self.assertEqual(poll(self.path,self.out.append,lambda _:rows,lambda:100),0)
        self.assertEqual(poll(self.path,self.out.append,lambda _:rows,lambda:102),1)
        self.assertEqual(poll(self.path,self.out.append,lambda _:rows,lambda:103),0)
        self.assertEqual(len(self.out),1)
    def test_retry_on_send_failure(self):
        poll(self.path,self.out.append,lambda _:[],lambda:100)
        rows=[row(CONTROLLER,'{"controller":"pool_recovered"}')]
        def fail(text): raise OSError('offline')
        with self.assertRaises(OSError): poll(self.path,fail,lambda _:rows,lambda:102)
        self.assertEqual(poll(self.path,self.out.append,lambda _:rows,lambda:103),1)

    def test_emergency_recovery_reports_actual_outcome(self):
        from pearl_hunter_events import RECOVERY
        rows=[row(RECOVERY,'{"emergency_recovery":"pool_verified"}'),
              row(RECOVERY,'{"emergency_recovery":"pool_unconfirmed"}',102,'b'*32),
              row(RECOVERY,'{"emergency_recovery":"no_hold"}',103,'c'*32)]
        result=events(rows,100,105)
        self.assertEqual(len(result),2)
        self.assertIn('Peryn',result[0][2])
        self.assertIn('не подтверждён',result[1][2])
