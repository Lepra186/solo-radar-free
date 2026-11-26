import tempfile
import unittest
from pathlib import Path
from pearl_hunter_phone_control import act,status,ENABLE,READY,HOLD,ATTEMPT,FULL
from pearl_hunter_telegram import private_create
from pearl_hunter_menu import select_update
from test_pearl_hunter_menu import update

class PhoneTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
    def on(self,timer=True):
        return act(self.root,'/auto_on',lambda:timer)
    def ready(self):
        private_create(self.root/READY,'TELEGRAM-CONTROL-READY')
    def test_local_consent_required(self):
        self.on()
        self.assertFalse((self.root/ENABLE).exists())
    def test_enable_disable_and_pool(self):
        self.ready()
        self.on()
        self.assertEqual((self.root/ENABLE).read_bytes(),b'HYBRID-10-PERCENT\n')
        self.assertEqual((self.root/ENABLE).stat().st_mode & 0o777,0o600)
        self.on()
        act(self.root,'/auto_off')
        self.assertFalse((self.root/ENABLE).exists())
        self.on()
        act(self.root,'/pool')
        self.assertFalse((self.root/ENABLE).exists())
    def test_hold_and_inactive_timer(self):
        self.ready()
        self.on(False)
        self.assertFalse((self.root/ENABLE).exists())
        private_create(self.root/HOLD,'blocked')
        self.on()
        self.assertFalse((self.root/ENABLE).exists())
        act(self.root,'/pool')
        self.assertTrue((self.root/HOLD).exists())
    def test_attempt_cannot_be_reset_from_phone(self):
        self.ready()
        private_create(self.root/ATTEMPT,'used')
        self.on()
        self.assertFalse((self.root/ENABLE).exists())
        private_create(self.root/FULL,'HYBRID-FULL')
        self.on()
        self.assertTrue((self.root/ENABLE).exists())
    def test_symlink_not_followed(self):
        self.ready()
        target=self.root/'other'
        target.write_text('untouched')
        (self.root/ENABLE).symlink_to(target)
        self.on()
        self.assertEqual(target.read_text(),'untouched')
        act(self.root,'/pool')
        self.assertEqual(target.read_text(),'untouched')
        self.assertFalse((self.root/ENABLE).is_symlink())
    def test_other_chat_and_stale_enable(self):
        rows=[update(1,'/auto_on',chat=456,sender=456),update(2,'/auto_on',stamp=939)]
        self.assertEqual(select_update(rows,123,0,1000),(3,None))
    def test_stop_wins(self):
        rows=[update(1,'/auto_off'),update(2,'/auto_on'),update(3,'/status')]
        self.assertEqual(select_update(rows,123,0,1000),(4,'/auto_off'))
    def test_status_does_not_claim_pool(self):
        self.assertIn('выключена',status(self.root))
        self.ready()
        self.on()
        self.assertIn('проверяется отдельно',status(self.root))
