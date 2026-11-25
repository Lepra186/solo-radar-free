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


class _AlertCaptured(Exception):
    pass


class RadarSmokeTests(unittest.TestCase):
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
