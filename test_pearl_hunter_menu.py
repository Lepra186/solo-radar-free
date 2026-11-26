import tempfile
import unittest
from pathlib import Path
from pearl_hunter_menu import select_update, poll, reply
from pearl_hunter_telegram import private_create, TOKEN, CHAT


def update(i, text='/status', chat=123, sender=123, kind='private', stamp=1000):
    return dict(update_id=i,message=dict(text=text,date=stamp,chat=dict(id=chat,type=kind),**{'from':dict(id=sender,is_bot=False)}))


class MenuTests(unittest.TestCase):
    def test_owner_only_and_fresh(self):
        rows=[update(1),update(2,chat=456,sender=456),update(3,sender=456),update(4,kind='group'),update(5,stamp=1001),update(6,stamp=399)]
        self.assertEqual(select_update(rows,123,0,1000),(7,'/status'))
    def test_latest_command_and_no_control(self):
        self.assertEqual(select_update([update(3,'/solo'),update(2,'💰 Бюджет'),update(1)],123,0,1000),(4,'/budget'))
    def test_old_offset(self):
        self.assertEqual(select_update([update(1)],123,2,1000),(2,None))
    def test_offset_persisted_no_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); private_create(root/TOKEN,'test'); private_create(root/CHAT,'123')
            calls=[]
            def request(token,method,payload):
                calls.append((method,payload))
                return [update(1)] if method=='getUpdates' else {}
            self.assertTrue(poll(root,request,lambda *a:'report',lambda:1000))
            self.assertFalse(poll(root,request,lambda *a:'report',lambda:1000))
            self.assertEqual([m for m,_ in calls],['getUpdates','sendMessage','getUpdates'])
            self.assertEqual(calls[-1][1]['offset'],2)
    def test_stale_report_not_filtered(self):
        self.assertEqual(reply(None,'/budget',lambda _: 'stale'),'stale')
    def test_rig_read_only(self):
        self.assertIn('390.00 TH/s',reply(None,'/rig',telemetry=lambda:dict(gpu_ths=[195,195],total_ths=390)))
    def test_budget_filter(self):
        self.assertIn('Виртуальный резерв:',reply(None,'/budget',lambda _: 'Возраст отчёта: 1\nВиртуальный резерв: 1 PRL'))
