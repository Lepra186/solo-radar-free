import os
import subprocess
import sys
import unittest
from pathlib import Path
from pearl_hunter_owned_slot import open_owner, proc_start

BOOT=Path('/proc/sys/kernel/random/boot_id').read_text().strip()

class OwnedSlotTests(unittest.TestCase):
    def test_current_owner(self):
        pid=os.getpid()
        fd=open_owner(pid,proc_start(pid),BOOT)
        os.close(fd)
    def test_wrong_start_or_boot(self):
        pid=os.getpid(); start=proc_start(pid)
        for s,b in ((start+1,BOOT),(start,'wrong')):
            with self.assertRaises(ValueError): open_owner(pid,s,b)
    def test_dead_owner(self):
        p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'])
        start=proc_start(p.pid)
        p.terminate(); p.wait(timeout=5)
        with self.assertRaises((OSError,ValueError)): open_owner(p.pid,start,BOOT)
    def test_invalid_identity(self):
        for pid in (True,0,1):
            with self.assertRaises(ValueError): open_owner(pid,0,BOOT)
    def test_owner_exits_during_open(self):
        p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'])
        start=proc_start(p.pid); fds=[]
        def opener(pid):
            fd=os.pidfd_open(pid); fds.append(fd)
            p.terminate(); p.wait(timeout=5)
            return fd
        with self.assertRaises((OSError,ValueError)): open_owner(p.pid,start,BOOT,opener=opener)
        with self.assertRaises(OSError): os.fstat(fds[0])

    def test_command_wraps_real_slot_without_launch(self):
        from pearl_hunter_owned_slot import command
        from pearl_hunter_hive_slot import EXE, UNIT
        args=[EXE,'--pool=ru.pearl.herominers.com:1200','--wallet=solo:prl1example']
        pid=os.getpid()
        cmd=command(pid,proc_start(pid),BOOT,args,1800)
        self.assertIn('--unit='+UNIT,cmd)
        self.assertIn('--property=RuntimeMaxSec=1800s',cmd)
        self.assertEqual(cmd[-3:],args)
        self.assertEqual(cmd[cmd.index('--')+1],'/usr/bin/python3')
        with self.assertRaises(ValueError): command(pid,proc_start(pid),BOOT,args,7200)

    def test_candidate_cgroup_only(self):
        from pearl_hunter_owned_slot import in_candidate_unit
        from pearl_hunter_hive_slot import UNIT
        self.assertTrue(in_candidate_unit('0::/system.slice/'+UNIT))
        self.assertFalse(in_candidate_unit('0::/system.slice/'+UNIT+'-other'))
        self.assertFalse(in_candidate_unit('0::/system.slice/pearl-hunter-shadow.service'))
