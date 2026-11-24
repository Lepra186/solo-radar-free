import unittest
from datetime import datetime, timezone
from website_research import extract, enrich, public_page

class WebsiteResearchTest(unittest.TestCase):
    def test_claims_and_same_host_docs(self):
        raw='<h1>GPU Ethash</h1><p>Mainnet launch: 14 November 2026</p><p>Block reward: 4 QU</p><p>Pool fee: 1%</p><a href="/docs/mining">Docs</a><a href="https://other.example/docs">Other</a><script>Block reward: 999 QU</script>'
        data,links=extract(raw,"https://coin.example/")
        self.assertEqual(data["launch_date"],"2026-11-14")
        self.assertEqual(data["block_reward"],"4 QU")
        self.assertEqual(data["pool_fee_percent"],1)
        self.assertEqual(data["algorithm"],"Ethash")
        self.assertEqual(links,["https://coin.example/docs/mining"])
        self.assertIsNone(data["launch_utc"])
    def test_reject_private_and_http(self):
        for url in ("https://127.0.0.1/","http://coin.example/","https://user:pass@coin.example/"):
            with self.assertRaises(ValueError): public_page(url)
    def test_enrich_and_cache(self):
        topics={"tg:1":{"title":"Coin Name: Nova GPU PoW Ethash blockchain","body":"GPU mining Ethash PoW blockchain","links":{"website":"https://coin.example/"}}}
        now=datetime(2026,11,24,tzinfo=timezone.utc)
        stats=enrich(topics,now,fetch=lambda _: "<p>Block reward: 4 NOVA</p>")
        self.assertEqual(stats["records_enriched"],1)
        self.assertEqual(topics["tg:1"]["website_research"]["block_reward"],"4 NOVA")
        self.assertEqual(enrich(topics,now,fetch=lambda _: self.fail("unexpected"))["sites_checked"],0)
