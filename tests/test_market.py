"""시세 계산 시험 (인터넷 없이 실행):  python -m unittest discover tests"""

import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from briefing import market as mk  # noqa: E402
from briefing.market_page import build_market_page  # noqa: E402
from briefing.models import Briefing  # noqa: E402

KST, NY = ZoneInfo("Asia/Seoul"), ZoneInfo("America/New_York")


def ts(tz, *a):
    return int(datetime(2026, *a, tzinfo=tz).timestamp())


def chart(tz, bars, price, t, hours=((9, 0), (15, 30)), kind="INDEX", session=None):
    """bars = [(월, 일, 종가)], session = 야후가 알려 주는 '현재 거래일' (월, 일)"""
    m, d = session or bars[-1][:2]
    (oh, om), (ch, cm) = hours
    return {"timestamp": [ts(tz, a, b, oh, om) for a, b, _ in bars],
            "indicators": {"quote": [{"close": [c for *_, c in bars]}]},
            "meta": {"gmtoffset": int(datetime(2026, m, d, tzinfo=tz).utcoffset().total_seconds()),
                     "regularMarketTime": t, "regularMarketPrice": price, "instrumentType": kind,
                     "currentTradingPeriod": {"regular": {"start": ts(tz, m, d, oh, om), "end": ts(tz, m, d, ch, cm)}}}}


def fetch(res, now, prev=None, prev_close=None):
    day = {"meta": {"chartPreviousClose": prev_close}}
    with mock.patch.object(mk, "_chart", lambda s, q, t: day if "range=1d" in q else res):
        return mk.fetch_one("X", prev=prev, now=now)


KQ = [(12, 18, 746.92), (12, 21, 759.19)]


class Missing(unittest.TestCase):
    """12/24 아침 코스닥: 12/22 종가가 비어 있어 '-' 로 나왔던 상황."""
    res = chart(KST, KQ + [(12, 22, None), (12, 23, 740.53)], 740.53, ts(KST, 12, 23, 20, 5))
    now = ts(KST, 12, 24, 7, 28)

    def test_unknown_without_history(self):
        self.assertIsNone(fetch(self.res, self.now, prev_close=759.19)["d1"])

    def test_filled_from_saved(self):
        q = fetch(self.res, self.now, {"closes": {"2026-12-21": 759.19, "2026-12-22": 744.27}})
        self.assertEqual(q["d1"], -0.5)
        self.assertEqual(q["closes"]["2026-12-23"], 740.53)

    def test_filled_from_old_format_file(self):
        old = {"price": 744.27, "at": "2026-12-22T20:05+09:00", "fetched_at": "2026-12-23T07:41+09:00"}
        self.assertEqual(fetch(self.res, self.now, old)["d1"], -0.5)
        # 장중에 저장된 가격은 종가로 쓰지 않음
        old = {"price": 748.07, "at": "2026-12-22T11:54+09:00", "fetched_at": "2026-12-22T12:14+09:00"}
        self.assertIsNone(fetch(self.res, self.now, old)["d1"])

    def test_row_absent(self):
        res = chart(KST, KQ + [(12, 23, 740.53)], 740.53, ts(KST, 12, 23, 20, 5))
        self.assertEqual(fetch(res, self.now, {"closes": {"2026-12-22": 744.27}})["d1"], -0.5)

    def test_split_ignores_saved(self):
        q = fetch(self.res, self.now, {"closes": {"2026-12-21": 7591.9, "2026-12-22": 7442.7}})
        self.assertIsNone(q["d1"])

    def test_intraday_not_saved(self):
        res = chart(KST, KQ + [(12, 22, 748.0)], 748.0, ts(KST, 12, 22, 11, 54))
        q = fetch(res, ts(KST, 12, 22, 12, 14))
        self.assertNotIn("2026-12-22", q["closes"])
        self.assertFalse(q["closed"])


class Futures(unittest.TestCase):
    def test_last_trade_is_not_saved_as_close(self):
        res = chart(NY, [(12, 22, 84.34), (12, 23, 81.18)], 81.18, ts(NY, 12, 23, 16, 59), ((9, 30), (16, 0)), "FUTURE")
        self.assertEqual(list(fetch(res, ts(KST, 12, 24, 7, 28))["closes"]), ["2026-12-22"])


class Keep(unittest.TestCase):
    cfg = {"groups": [{"id": "index", "name": "주요 지수", "items": [{"name": "가", "symbol": "A"}, {"name": "나", "symbol": "B"}]}]}
    prev = {"fetched_at": "2026-12-24T07:28+09:00", "groups": [{"id": "index", "name": "주요 지수", "items": [
        {"name": "나", "symbol": "B", "unit": "", "price": 5.0, "d1": 1.0, "d5": 1.0, "m1": 1.0, "spark": [], "at": "2026-12-23T20:05+09:00"}]}]}

    def snap(self, ok):
        with mock.patch.object(mk, "fetch_one", lambda s, prev=None: {"price": 1.0, "d1": 0, "d5": 0} if s in ok else None):
            return mk.fetch_snapshot(self.cfg, log=lambda *_: None, prev=self.prev)

    def test_failed_item_keeps_old_value(self):
        b = self.snap("A")["groups"][0]["items"][1]
        self.assertEqual((b["price"], b["d1"], mk.day_label(b)), (5.0, 1.0, "12/23 시세"))

    def test_all_failed_is_no_data(self):
        self.assertFalse(mk.has_data(self.snap("")))

    def test_older_day_does_not_replace(self):
        res = chart(KST, KQ, 759.19, ts(KST, 12, 21, 20, 5))
        self.assertIsNone(fetch(res, ts(KST, 12, 24, 7, 28), {"day": "2026-12-23", "closes": {}}))


class Closed(unittest.TestCase):
    kr = KQ + [(12, 22, 744.27), (12, 23, 740.53), (12, 24, 737.23)]
    at = ts(KST, 12, 24, 20, 5)

    def test_normal_morning(self):
        q = fetch(chart(KST, self.kr, 737.23, self.at), ts(KST, 12, 25, 7, 28))
        self.assertFalse(q["closed"])

    def test_holiday(self):
        for extra in ([], [(12, 25, None)]):   # 야후가 휴장일에 빈칸을 넣든 안 넣든 0.00% 가 되면 안 됨
            q = fetch(chart(KST, self.kr + extra, 737.23, self.at), ts(KST, 12, 26, 7, 28))
            self.assertTrue(q["closed"])
            self.assertEqual(q["d1"], -0.45)
            self.assertEqual(mk.day_label(q), "휴장 · 12/24 종가")

    def test_after_holiday(self):
        """휴장일 빈칸 때문에 다음 거래일 등락률이 '-' 가 되지 않음."""
        res = chart(KST, self.kr + [(12, 25, None), (12, 28, 744.6)], 744.6, ts(KST, 12, 28, 20, 5))
        q = fetch(res, ts(KST, 12, 29, 7, 28), {"closes": {}, "off": ["2026-12-25"]})
        self.assertFalse(q["closed"])
        self.assertEqual(q["d1"], 1.0)

    def test_us(self):
        us = [(12, 22, 7318.07), (12, 23, 7378.44), (12, 24, 7430.93)]
        h = ((9, 30), (16, 0))
        # 12/24 단축 거래일: 한국 12/25 아침
        res = chart(NY, us, 7430.93, ts(NY, 12, 24, 13, 41), h)
        q = fetch(res, ts(KST, 12, 25, 7, 28))
        self.assertFalse(q["closed"])
        self.assertIn("2026-12-24", q["closes"])
        self.assertTrue(fetch(res, ts(KST, 12, 26, 7, 28))["closed"])
        # 평일 마감 직후 (시세 13분 전)
        res = chart(NY, us[:2], 7378.44, ts(NY, 12, 23, 17, 15), h)
        q = fetch(res, ts(KST, 12, 24, 7, 28))
        self.assertFalse(q["closed"])
        self.assertIn("2026-12-23", q["closes"])

    def test_crypto_never(self):
        res = chart(KST, self.kr, 737.23, self.at, kind="CRYPTOCURRENCY")
        self.assertFalse(fetch(res, ts(KST, 12, 26, 7, 28))["closed"])


class Page(unittest.TestCase):
    def item(self, name, d1, closed):
        return {"name": name, "symbol": name, "unit": "", "price": 100.0, "d1": d1, "d5": 1.0, "m1": 2.0,
                "spark": [99, 100], "at": "", "day": "2026-12-24", "closed": closed}

    def page(self, *items):
        snap = {"fetched_at": "2026-12-26T07:28+09:00", "groups": [{"id": "index", "name": "주요 지수", "items": list(items)}]}
        return build_market_page("시험", Briefing(top3=[], sections=[], ai_used=True), snap), mk.prompt_block(snap)

    def test_closed_not_counted(self):
        html, prompt = self.page(self.item("코스피", 0.4, True), self.item("닛케이225", -1.0, False))
        self.assertIn("<strong>0</strong><span>오른 지수", html)
        self.assertIn("<strong>1</strong><span>내린 지수", html)
        self.assertIn('<span class="off">휴장 · 12/24 종가</span>', html)
        self.assertIn("휴장: 코스피<", html)
        self.assertIn("코스피 100.00 (+0.4%/+1.0%, 휴장 · 12/24 종가)", prompt)

    def test_all_closed(self):
        html, _ = self.page(self.item("코스피", 0.4, True))
        self.assertIn("<strong>1</strong><span>오른 지수", html)
        self.assertIn("휴장 · 직전 거래일 기준", html)

    def test_old_snapshot_still_renders(self):
        x = self.item("코스피", 0.4, False)
        del x["closed"], x["day"]
        self.assertNotIn('class="off"', self.page(x)[0])


if __name__ == "__main__":
    unittest.main()
