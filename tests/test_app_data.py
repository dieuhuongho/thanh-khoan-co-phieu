import json
import math

import pandas as pd

from src.app import data as D
from src.finance.liquidity import add_book_metrics


def _row(sym, bid, ask, bidvol, askvol):
    r = {f"{s}{k}{i}": math.nan for s in ("bid", "ask") for k in ("Price", "Vol") for i in (1, 2, 3)}
    r.update({"symbol": sym, "bidPrice1": bid, "askPrice1": ask, "bidVol1": bidvol, "askVol1": askvol})
    return r


def _metrics(rows):
    return add_book_metrics(pd.DataFrame(rows)).set_index("symbol")


def test_exit_cost_tiers_and_partial_fill_is_risky():
    m = _metrics([
        _row("AAA", 10_000, 10_010, 1e6, 1e6),   # rất sâu, spread hẹp
        _row("BBB", 10_000, 10_050, 1e6, 1e6),
        _row("CCC", 10_000, 10_100, 1e6, 1e6),
        _row("DDD", 10_000, 10_010, 10, 10),     # spread hẹp nhưng chỉ 100 nghìn đồng -> không đủ chỗ
    ])
    c = D.exit_cost(m, 1e9, "sell")
    assert c.loc["DDD", "tier"] == "Rủi ro" and not c.loc["DDD", "full"]
    assert c.loc["AAA", "full"]
    assert abs(c.loc["AAA", "cost_vnd"] - c.loc["AAA", "cost_bps"] / 1e4 * c.loc["AAA", "filled_vnd"]) < 1e-6


def test_one_sided_book_not_measurable():
    m = _metrics([_row("CEI", 31_900, math.nan, 5e4, math.nan), _row("AAA", 10_000, 10_010, 1e6, 1e6)])
    c = D.exit_cost(m, 1e8, "sell")
    assert c.loc["CEI", "tier"] == "Không đo được"


def test_walk_book_matches_simulation():
    m = _metrics([_row("AAA", 10_000, 10_010, 100, 100)])
    w = D.walk_book(m.loc["AAA"], 2_000_000, "sell")
    assert w.loc[0, "KL khớp"] == 100 and w["Giá trị khớp"].sum() == 1_000_000


def test_has_data_and_quality(tmp_path):
    day = tmp_path / "2026-11-13"
    day.mkdir()
    (day / "stream.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"recv_ts": "2026-11-13T09:00:00+07:00", "event": "stale"},
        {"recv_ts": "2026-11-13T09:00:05+07:00", "event": "market_write_error"},
    ]), encoding="utf-8")
    assert not D.has_data("2026-11-13", tmp_path)
    q = D.quality(day)
    assert q["stale"] == 1 and q["write_error"] == 1 and q["vn30_snapshots"] == 0
    (day / "rest_snapshots.jsonl").write_text(json.dumps({"recv_ts": "2026-11-13T09:20:00+07:00", "rows": []}),
                                              encoding="utf-8")
    assert D.has_data("2026-11-13", tmp_path)
    assert D.available_days(tmp_path) == ["2026-11-13"]
