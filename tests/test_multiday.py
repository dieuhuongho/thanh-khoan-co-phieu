import gzip
import json

import numpy as np
import pandas as pd

from src.app import multiday as MD


def _raw(minutes=60, one_sided_every=0):
    """Ảnh 1 phút cho 2 mã: AAA sổ lệnh dày, BBB mỏng (bán 1 tỷ không đủ chỗ)."""
    rows = []
    t0 = pd.Timestamp("2026-11-20 09:15", tz="Asia/Ho_Chi_Minh")
    for k in range(minutes):
        ts = (t0 + pd.Timedelta(minutes=k)).isoformat()
        for sym, vol in (("AAA", 1_000_000), ("BBB", 1_000)):
            r = {"recv_ts": ts, "symbol": sym, "exchange": "HOSE", "session": "LO"}
            for i in (1, 2, 3):
                r.update({f"bidPrice{i}": 20_000 - 50 * (i - 1), f"bidVol{i}": vol,
                          f"askPrice{i}": 20_050 + 50 * (i - 1), f"askVol{i}": vol})
            if sym == "BBB" and one_sided_every and k % one_sided_every == 0:
                r.update({f"bidPrice{i}": np.nan for i in (1, 2, 3)})
            rows.append(r)
    return pd.DataFrame(rows)


def test_summarize_minutes_spread_costs():
    s = MD.summarize(_raw(60, one_sided_every=4))
    assert s.loc["AAA", "minutes"] == 60
    assert round(s.loc["AAA", "spread_bps"], 1) == 25.0          # 50đ / 20.025đ
    assert s.loc["AAA", "one_sided_pct"] == 0 and s.loc["BBB", "one_sided_pct"] == 25.0
    assert s.loc["AAA", "notfull_sell_1000tr"] == 0               # 3 tỷ chờ mua đủ cho lệnh 1 tỷ
    assert s.loc["BBB", "notfull_sell_1000tr"] == 100             # chỉ ~60 triệu chờ mua
    assert s.loc["AAA", "cost_sell_100tr"] <= s.loc["AAA", "cost_sell_10000tr"]


def test_day_summary_requires_finished_session_and_caches(tmp_path):
    base, cache = tmp_path / "raw", tmp_path / "cache"
    day = base / "2026-11-20"
    day.mkdir(parents=True)
    with gzip.open(day / "market_snapshots.jsonl.gz", "wt", encoding="utf-8") as fh:
        for ts, g in _raw(20).groupby("recv_ts"):
            rows = g.drop(columns=["recv_ts", "session"]).rename(columns={"exchange": "exchangeCode"})
            fh.write(json.dumps({"recv_ts": ts, "rows": rows.to_dict("records")}) + "\n")
    assert MD.day_summary("2026-11-20", base, cache).empty          # chưa có eod.json: phiên chưa xong
    (day / "eod.json").write_text("{}", encoding="utf-8")
    s = MD.day_summary("2026-11-20", base, cache)
    assert set(s.index) == {"AAA", "BBB"} and any(cache.iterdir())
    again = MD.day_summary("2026-11-20", base, cache)             # đọc lại từ bộ đệm
    pd.testing.assert_series_equal(s["spread_bps"], again["spread_bps"], check_names=False)


def test_panel_and_summary_table():
    s1, s2 = MD.summarize(_raw(30)), MD.summarize(_raw(30, one_sided_every=2))
    p = MD.panel({"2026-11-19": s1, "2026-11-20": s2}, ["AAA", "BBB", "ZZZ"], "sell", 1e9)
    assert set(p["symbol"]) == {"AAA", "BBB"} and len(p) == 4
    t = MD.summary_table(p, ["AAA", "BBB"], "sell", "1 tỷ").set_index("metric")
    assert t.loc["Số phiên có dữ liệu", "AAA"] == 2
    assert t.loc["% thời gian sổ lệnh một phía", "BBB"] == 25.0   # (0% + 50%) / 2
    assert t.loc["Độ dao động chi phí giữa các phiên (bps)", "better"] == "low"
