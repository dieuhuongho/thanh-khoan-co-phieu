import gzip
import json
import math
from types import SimpleNamespace

import numpy as np

from src.app import data as D
from src.finance.history import corwin_schultz, symbol_metrics
from src.ssi_api.history import pick_factor, split_bars, weekdays


def bar(t, o, h, l, c, v, val):
    return SimpleNamespace(trading_date=t, open_price=o, high_price=h, low_price=l, close_price=c, volume=v, value=val)


def test_corwin_schultz_zero_for_flat_and_positive_for_wide_ranges():
    flat = corwin_schultz(np.full(10, 100.0), np.full(10, 100.0))
    assert np.allclose(flat, 0.0)
    h = np.array([101, 102, 101, 103, 102, 101.0])
    l = np.array([99, 99.5, 99, 100, 99.5, 99.0])
    s = corwin_schultz(h, l)
    assert len(s) == 5 and np.all(s >= 0)
    wider = corwin_schultz(h + 2, l - 2)
    assert np.nanmedian(wider) >= np.nanmedian(s) - 1e-12  # biên độ rộng hơn -> spread ước tính không thấp hơn
    assert corwin_schultz(np.array([100.0]), np.array([99.0])).size == 0
    bad = corwin_schultz(np.array([0.0, 100.0]), np.array([0.0, 99.0]))
    assert math.isnan(bad[0])  # giá không hợp lệ -> NaN, không văng lỗi


def test_split_bars_groups_by_day_and_sorts():
    bars = [bar("2026/11/13 09:16:00", 1, 2, 1, 2, 10, 20), bar("2026/11/13 09:15:00", 1, 1, 1, 1, 5, 5),
            bar("2026/11/16 09:15:00", 3, 3, 3, 3, 1, 3)]
    out = split_bars(bars)
    assert set(out) == {"2026-11-13", "2026-11-16"}
    assert [r[0] for r in out["2026-11-13"]] == ["09:15:00", "09:16:00"]


def test_pick_factor_handles_thousand_dong_candles():
    rows = [["09:15:00", 45.4, 45.5, 45.3, 45.45, 100, 4_545_000]]
    assert pick_factor(rows, 45_350.0) == 1000.0       # có giá tham chiếu bằng đồng
    assert pick_factor([["09:15:00", 45400, 45500, 45300, 45450, 1, 1]], 45_350.0) == 1.0
    assert pick_factor(rows, None, "1") == 1.0 and pick_factor(rows, None, "1000") == 1000.0


def test_weekdays_skips_weekend():
    from datetime import date
    assert [d.day for d in weekdays(date(2026, 11, 13), date(2026, 11, 17))] == [13, 16, 17]


def test_symbol_metrics_and_history_table(tmp_path):
    m1 = [[f"{9 + (15 + i) // 60:02d}:{(15 + i) % 60:02d}:00", 100, 100 + (i % 3), 99 - (i % 2), 100 + (i % 2),
           1000, 100_000] for i in range(80)]
    daily = {"price_change_percent": 0.5, "close_price": 100, "total_foreign_buy_value": 5e9,
             "total_foreign_sell_value": 2e9, "total_foreign_room": 1000, "remain_foreign_room": 400,
             "total_match_value": 2e6}
    r = symbol_metrics(m1, daily)
    assert r["bars"] == 80 and (math.isnan(r["cs_bps"]) or r["cs_bps"] > 0)
    assert r["foreign_net"] == 3e9 and r["room_used_pct"] == 60
    flat = symbol_metrics([[f"{9 + (15 + i) // 60:02d}:{(15 + i) % 60:02d}:00", 100, 100, 100, 100, 1, 100]
                           for i in range(80)], None)
    assert math.isnan(flat["cs_bps"])  # nến phẳng: không ước tính được, không phải "0 bps"
    assert symbol_metrics([], None)["bars"] == 0
    thin = symbol_metrics(m1[:10], daily)  # mã ít nến: không ước tính, nhưng vẫn có giá đóng và giá trị
    assert math.isnan(thin["cs_bps"]) and math.isnan(thin["amihud"]) and thin["close"] > 0

    day = tmp_path / "2026-11-13"
    day.mkdir()
    payload = {"provider": "SSI FastConnect", "vn30": ["AAA"],
               "symbols": {"AAA": {"board": "HOSE", "m1": m1, "daily": daily},
                           "BBB": {"board": "HNX", "m1": [], "daily": None}}}
    with gzip.open(day / "ssi_history.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(payload, fh)
    assert D.has_history("2026-11-13", tmp_path) and D.has_data("2026-11-13", tmp_path)
    t = D.history_table(D.load_history("2026-11-13", tmp_path))
    assert set(t.index) == {"AAA", "BBB"}
    assert D.history_filter(t, "VN30", ["AAA"]).index.tolist() == ["AAA"]
    assert D.history_filter(t, "HNX", ["AAA"]).index.tolist() == ["BBB"]
