"""속보 기록 줄이기 시험 (인터넷 없이 실행):  python -m unittest discover tests"""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from briefing import breaking as bk  # noqa: E402

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)


def story(hours_ago, flagged=False, size=1):
    return {"kind": "global", "urls": ["0123456789ab"] * size, "words": [], "flagged": flagged,
            "first_seen": NOW.isoformat(), "last_seen": (NOW - timedelta(hours=hours_ago)).isoformat()}


class Trim(unittest.TestCase):
    def trim(self, seen):
        state = {"seen": seen, "items": [], "usage": []}
        bk.trim_seen(state, NOW)
        return state

    def test_age(self):
        kept = self.trim([story(29), story(31), story(47, True), story(49, True)])["seen"]
        self.assertEqual([s["flagged"] for s in kept], [False, True])

    def test_count(self):
        kept = self.trim([story(40, True)] + [story(i / 100) for i in range(2000)])["seen"]
        self.assertEqual(len(kept), 1500)
        self.assertTrue(kept[-1]["flagged"])

    def test_size(self):
        state = self.trim([story(40, True)] + [story(i / 100, size=60) for i in range(1000)])
        self.assertLessEqual(len(bk._dump(state).encode()), 400_000)
        self.assertTrue(any(s["flagged"] for s in state["seen"]))
        self.assertEqual(max(s["last_seen"] for s in state["seen"]), NOW.isoformat())   # 최근 것이 남음


if __name__ == "__main__":
    unittest.main()
