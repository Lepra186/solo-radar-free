import json
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_regime import history_gate, history_path


class RegimeTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.account = 'a'*64

    def config(self, value):
        (self.root/'fork-boundary.json').write_text(json.dumps(value))

    def gate(self, height=99, stamp=1000):
        n = dict(live=False, sources=[dict(source='Peryn',unit='MAC/s',status='validated_point',height=height,provider_timestamp=stamp)])
        return history_gate(self.root,n,1000)

    def test_unconfigured_is_legacy_not_verified(self):
        self.assertEqual(self.gate(),('legacy','fork_height_not_configured'))

    def test_boundary_stops_legacy_even_with_same_algorithm(self):
        self.config({'activation_height':100})
        self.assertEqual(self.gate(),('legacy','before_configured_fork'))
        for height in (100,101):
            self.assertEqual(self.gate(height),(None,'fork_adapter_not_accepted'))

    def test_missing_or_stale_height_blocks(self):
        self.config({'activation_height':100})
        self.assertIsNone(self.gate(stamp=879)[0])
        self.assertIsNone(self.gate(stamp=1001)[0])
        self.assertIsNone(history_gate(self.root,{},1000)[0])

    def test_invalid_configuration_blocks(self):
        for cfg in ({},{'activation_height':True},{'activation_height':0}):
            self.config(cfg)
            self.assertIsNone(self.gate()[0])

    def test_distinct_paths_and_no_mutation(self):
        old = history_path(self.root,self.account)
        old.write_text('history')
        new = history_path(self.root,self.account,'fp8-epoch-1')
        self.assertNotEqual(old,new)
        self.assertEqual(old.read_text(),'history')
        self.assertFalse(new.exists())
        with self.assertRaises(ValueError): history_path(self.root,self.account,'../bad')
