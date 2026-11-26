import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pearl_hunter_share_guard import accepted_message, read_shares, UNIT

class BinaryTests(unittest.TestCase):
    def test_colored_text_and_bytes(self):
        message='09:38:05 [pearlhash] \x1b[32mGPU 0 Share accepted\x1b[0m (77 ms)'
        self.assertTrue(accepted_message(message))
        self.assertTrue(accepted_message(list(message.encode())))
    def test_bad_bytes_and_rejections(self):
        for value in ([256], [True], [255], None, 'GPU 0 Share accepted (77 ms)', '[pearlhash] GPU 1 Share rejected (77 ms)'):
            self.assertFalse(accepted_message(value))
    def test_binary_current_invocation_only(self):
        inv='a'*32
        row=dict(_SYSTEMD_INVOCATION_ID=inv,_SYSTEMD_UNIT=UNIT,__MONOTONIC_TIMESTAMP='150000000',MESSAGE=list(b'[pearlhash] GPU 0 Share accepted (77 ms)'))
        rows=[row,dict(row,_SYSTEMD_INVOCATION_ID='b'*32),dict(row,__MONOTONIC_TIMESTAMP='99000000'),dict(row,__MONOTONIC_TIMESTAMP='210000000')]
        with patch('pearl_hunter_share_guard.subprocess.run',side_effect=[SimpleNamespace(stdout=inv),SimpleNamespace(stdout='\n'.join(map(json.dumps,rows))) ]):
            self.assertEqual(read_shares(100,200),[150])
