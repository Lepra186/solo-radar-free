"""Regression test for scheduled alert formatting after processing RSS news."""
import json
import unittest
from urllib.error import HTTPError
from email.message import Message
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import radar
from coin_filter import classify, early_pow_watch


class _AlertCaptured(Exception):
    pass


class RadarSmokeTests(unittest.TestCase):
    def test_launch_age_distinguishes_discovery(self):
        now = datetime(2026, 11, 29, tzinfo=timezone.utc)
        old = {"body":"Keryx GPU PoW mainnet launch 2026-04-26 12:00 UTC", "date":"2026-04-21T12:00:00Z"}
        self.assertEqual(radar.launch_age(old, now)[0], "historical_launch")
        self.assertNotIn("РАННИЙ", radar.candidate_heading(old, "EARLY", now))
        self.assertEqual(radar.launch_age({"body":"GPU PoW", "date":"2026-04-21T12:00:00Z"}, now)[0], "old_publication")
        self.assertEqual(radar.launch_age({"body":"GPU PoW", "kind":"repository", "date":"2026-04-21T12:00:00Z"}, now)[0], "unknown_launch")
        self.assertEqual(radar.launch_age({"body":"GPU PoW mainnet launch 2026-12-01 12:00 UTC"}, now)[0], "early_claim")
        self.assertEqual(radar.launch_age({"body":"GPU PoW", "date":now.isoformat()}, now)[0], "unknown_launch")

    def test_commonfoundry_old_mainnet_not_new(self):
        now=datetime(2026,12,2,tzinfo=timezone.utc)
        item={"kind":"repository","title":"CommonFoundry",
              "body":"CommonFoundry is a proof-of-work network with GPU mining. Mainnet has been live since 3 October 2026 at 17:00",
              "repo_updated":"2026-12-02T00:00:00Z",
              "facts":{"launch_claim_utc":None}}
        self.assertEqual(radar.launch_age(item,now)[0],"historical_launch")
        self.assertNotIn("НОВАЯ",radar.candidate_heading(item,"WATCH",now))
    def test_calendar_dates_not_fabricated_utc(self):
        now=datetime(2026,12,2,tzinfo=timezone.utc)
        for text in ("Mainnet launched on December 1, 2026","Mainnet launch 2026-12-01","Mainnet has been live since 1 December 2026"):
            self.assertEqual(radar.launch_age({"body":text},now)[0],"calendar_claim")
        self.assertEqual(radar.launch_age({"body":"New miner release 2026-12-01"},now)[0],"unknown_launch")

    def test_duplicate_notification_cross_source(self):
        seen={"gh:12":{"links":{"explorer":"https://explorer.example.org/"}}}
        delivered={"gh:12":"2026-11-29T00:00:00Z"}
        self.assertTrue(radar.previously_delivered("btt:1", {"links":{"explorer":"https://explorer.example.org"}}, delivered, seen))
        self.assertTrue(radar.previously_delivered("gh-12", {}, delivered, seen))
        self.assertFalse(radar.previously_delivered("btt:2", {"facts":{"ticker":"QU"}}, delivered, seen))


    def test_prelaunch_to_active_and_historical_age(self):
        now = datetime(2026, 11, 29, tzinfo=timezone.utc)
        record = {"title": "Mercatura (MCA)", "url": "https://mercaturacore.com/",
                  "kind": "announcement",
                  "body": "Mercatura is an independent proof-of-work cryptocurrency. Mainnet is not yet live."}
        self.assertTrue(early_pow_watch("tg:test:99", record))
        self.assertEqual(classify("tg:test:99", record)[1], "mainnet_not_launched")
        active = dict(record, body="Mercatura is an independent PoW cryptocurrency. Mainnet live. Native CUDA mining.")
        self.assertFalse(early_pow_watch("tg:test:99", active))
        self.assertEqual(classify("tg:test:99", active)[0], "coin_candidate")
        pending = radar.refresh_prelaunch({"tg:test:99": record}, {}, now)
        self.assertEqual(radar.refresh_prelaunch({"tg:test:99": active}, pending, now), {})
        artifact = dict(record, title="Mining pool for Mercatura", body=record["body"])
        self.assertFalse(early_pow_watch("tg:test:100", artifact))
        token = dict(record, body="New proof-of-work coin; ERC-20 token; mainnet not yet live.")
        self.assertFalse(early_pow_watch("tg:test:101", token))

    def test_scheduled_scan_watches_mercatura_without_pool_noise(self):
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        btt_board = "https://bitcointalk.org/index.php?board=159.0"
        btt_thread = "https://bitcointalk.org/index.php?topic=5595967.0"
        catalog = {"coins": []}
        new_row = {"name": "CatalogOnly", "symbol": "CTO", "algorithm": "KawPow",
                   "pools_reported": 1, "source": "https://example.org/catalog"}
        good = {"key": "good", "url": "https://example.org/nova", "kind": "announcement",
                "title": "[ANN] Nova | KawPow GPU PoW coin | Mainnet",
                "body": "Nova GPU proof of work KawPow mainnet launch 2026-11-30 10:30 UTC with SOLO pool mining",
                "source": "Synthetic announcement", "date": now.isoformat()}
        pool = dict(good, title="NRGdigital/gpupool-rvn-solo",
                    body="Ravencoin solo mining pool for this KawPow GPU PoW blockchain.",
                    url="https://github.com/NRGdigital/gpupool-rvn-solo", kind="repository")
        checked = []
        sent = []

        def fetch(url):
            if url == btt_board:
                return '<a href="?topic=5595967.0">[MAINNET DEC 1] Mercatura (MCA) | MercaHash</a>'
            if url == btt_thread:
                checked.append(url)
                # Paraphrased pre-launch description, intentionally no GPU proof.
                return ('<div class="post">Mercatura is an independent proof-of-work cryptocurrency. '
                        'Mainnet launch is scheduled for December 1, 2026, pending validation. '
                        'The public testnet is live. Mainnet is not yet live.</div>')
            raise RuntimeError("offline fixture")

        with TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            path.write_text(json.dumps({"initialized": True, "baseline_done": True,
                                       "second_user_welcomed": True, "topics": {}}), encoding="utf-8")
            with patch.multiple(radar, TOKEN="test-token", CHAT="123", STATE=path, NOW=now,
                BTT=(btt_board,), RSS=(), POOL_NEWS=(), CHANNELS=(),
                discover_github=lambda *args, **kwargs: ({"fake:1": good, "gh:42": pool}, 1),
                fetch=fetch, notify=sent.append,
                refresh_mining_scan=lambda *args: (catalog, True),
                catalog_discovery=lambda *args: ({"pending": {"catalog": new_row}}, [new_row]),
            ), patch("urllib.request.urlopen", side_effect=RuntimeError("offline fixture")):
                radar.main()
                result = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(checked, [btt_thread])
                self.assertEqual(result["prelaunch_watch"]["btt:5595967"]["status"], "prelaunch_unverified")
                self.assertEqual(result["topics"]["gh:42"]["coin_class"], "non_coin")
                self.assertIn("catalog", result["pool_discovery"]["pending"])
                self.assertEqual(len(sent), 1)
                self.assertIn("Nova", sent[0])
                # Unchanged thread title uses the cache on the next scan.
                radar.main()
                self.assertEqual(checked, [btt_thread])
                self.assertEqual(len(sent), 1)

    def test_bitcointalk_http_error_records_status_and_retry(self):
        headers = Message()
        headers["Retry-After"] = "3600"
        error = HTTPError("https://bitcointalk.org/", 429, "rate limited", headers, None)
        self.assertEqual(radar.btt_error(error), {
            "status": "error", "error": "HTTPError",
            "http_code": 429, "retry_after": "3600",
        })

    def test_bitcointalk_timeout_has_no_fake_http_status(self):
        self.assertEqual(radar.btt_error(TimeoutError()), {
            "status": "error", "error": "TimeoutError",
        })

    def test_rss_description_does_not_break_candidate_alert(self):
        now = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
        body = ("Nova GPU proof of work KawPow mainnet launch "
                "2026-11-24 10:30 UTC with SOLO pool mining")
        candidate = {
            "title": "Nova GPU PoW mainnet launch",
            "body": body,
            "url": "https://example.org/nova",
            "source": "Synthetic announcement",
            "date": now.isoformat(),
            "kind": "announcement",
        }
        rss = (
            "<rss><channel><item><title>Mining news</title>"
            "<link>https://example.org/news</link>"
            "<pubDate>Mon, 23 Nov 2026 11:00:00 GMT</pubDate>"
            "<description>Daily mining update</description>"
            "</item></channel></rss>"
        )
        def capture_alert(message):
            self.assertIn("GPU:", message)
            self.assertIn("Nova GPU PoW mainnet launch", message)
            self.assertIn("Источник: Synthetic announcement", message)
            raise _AlertCaptured()

        with TemporaryDirectory() as temp:
            state_file = Path(temp) / "state.json"
            state_file.write_text(json.dumps({
                "initialized": True,
                "baseline_done": True,
                "second_user_welcomed": True,
                "topics": {}
            }), encoding="utf-8")
            with patch.multiple(
                radar,
                TOKEN="test-token",
                CHAT="123",
                STATE=state_file,
                NOW=now,
                BTT=(),
                RSS=("https://example.org/feed",),
                POOL_NEWS=(),
                CHANNELS=(),
                discover_github=lambda fetch, now, **kwargs: ({"synthetic:1": candidate}, 1),
                fetch=lambda url: rss,
                classify=lambda key, item: ("coin_candidate", ""),
                signal=lambda body, now: "EARLY",
                assess=lambda body, now: {"score": 12},
                notify=capture_alert,
            ):
                with self.assertRaises(_AlertCaptured):
                    radar.main()


if __name__ == "__main__":
    unittest.main()
