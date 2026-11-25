import tempfile
import unittest
from pathlib import Path
from pearl_hunter_monitor import cycle,parse

class MonitorTests(unittest.TestCase):
    def test_unverified_sources_never_enter_consensus(self):
        for name,data in [
            ("HeroMiners",{"config":{"coin":"pearl"},"network":{"height":100,"networkHashps":1e18}}),
            ("Kryptex pool",{"ticker":"PRL","height":100,"net_hashrate":1e18}),
            ("2Miners SOLO",{"hashrate":1e16,"now":1000})]:
            report,point=parse(name,data,1000)
            self.assertFalse(report["eligible"])
            self.assertIsNone(point)
            self.assertIsNone(report["unit"])
    def test_failed_source_isolated(self):
        def fetch(name):
            if name=="HeroMiners":
                return {"config":{"coin":"pearl"},"network":{"height":100,"networkHashps":1e18}}
            raise TimeoutError()
        with tempfile.TemporaryDirectory() as d:
            result=cycle(Path(d)/"db",fetch,lambda:1000)
        self.assertEqual(result["signal"],"POOL")
        self.assertFalse(result["live"])
        self.assertEqual(len(result["sources"]),4)
        self.assertEqual(sum(r["status"]=="unavailable" for r in result["sources"]),3)
    def test_wrong_coin(self):
        with self.assertRaises(ValueError):
            parse("Kryptex pool",{"ticker":"BTC","height":1,"net_hashrate":1},1000)
    def test_peryn_alone_insufficient(self):
        from datetime import datetime,timezone
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"db"
            for now,h in [(1000,100),(4600,120)]:
                def fetch(name):
                    if name!="Peryn":
                        raise TimeoutError()
                    return dict(v=1,coin="PRL",network="mainnet",algorithm="pearlhash",
                        unit="MAC/s",updatedAt=datetime.fromtimestamp(now,timezone.utc).isoformat(),
                        networkStats=dict(height=h,hashrate=1e18))
                result=cycle(p,fetch,lambda:now)
            self.assertEqual(result["signal"],"POOL")
            self.assertEqual(result["reason"],"insufficient_verified_sources")
            self.assertTrue(result["sources"][-1]["eligible"])

    def test_observed_provider_aliases(self):
        from datetime import datetime,timezone
        data=dict(v=1,coin="PEARL",network="mainnet",algorithm="pearlhash",
                  unit="MAC/s",updatedAt=datetime.fromtimestamp(1000,timezone.utc).isoformat(),
                  networkStats=dict(height=148363,hashrate=106841104211996950000))
        report,p=parse("Peryn",data,1000)
        self.assertEqual(p.height,148363)
        self.assertEqual(report["unit"],"MAC/s")
        report,p=parse("Kryptex pool",{"ticker":"prl","height":148364,"net_hashrate":1e20},1000)
        self.assertFalse(report["eligible"])
        self.assertIsNone(p)
    def test_wrong_hero_coin(self):
        with self.assertRaises(ValueError):
            parse("HeroMiners",{"config":{"coin":"btc"},"network":{"height":100,"networkHashps":1e18}},1000)
