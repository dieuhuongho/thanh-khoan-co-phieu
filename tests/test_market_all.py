"""Toàn thị trường: quy tắc theo sàn, lọc cổ phiếu, ghi/đọc file lớn."""
import json
from datetime import time

from src.app import data as D
from src.data.parse import build_book
from src.finance.market import is_stock, normalize_exchange, session_from_clock, tick_size
from src.ssi_api.book import compact_row


def test_tick_size_by_exchange():
    assert tick_size(9_000, "HOSE") == 10 and tick_size(20_000, "HOSE") == 50 and tick_size(60_000, "HOSE") == 100
    assert tick_size(9_000, "HNX") == 100 and tick_size(9_000, "UPCOM") == 100


def test_only_stocks_on_three_exchanges():
    assert is_stock({"symbol": "HPG", "stockType": "ST", "exchangeCode": "HOSE"})
    assert is_stock({"symbol": "SHS", "stockType": "ST", "marketCode": "HNX"})
    assert not is_stock({"symbol": "CHPG2501", "stockType": "CW", "exchangeCode": "HOSE"})
    assert not is_stock({"symbol": "E1VFVN30", "stockType": "EF", "exchangeCode": "HOSE"})
    assert not is_stock({"symbol": "X", "stockType": "ST", "marketCode": "BOND"})
    assert normalize_exchange({"marketCode": "UPCOM"}) == "UPCOM"


def test_sessions_differ_by_exchange():
    assert session_from_clock(time(9, 5), "HOSE") == "ATO"
    assert session_from_clock(time(9, 5), "HNX") == "LO"       # HNX không có ATO
    assert session_from_clock(time(14, 35), "HNX") == "ATC"
    assert session_from_clock(time(14, 50), "UPCOM") == "LO"   # UPCOM khớp liên tục tới 15:00


def test_build_book_tags_exchange_and_drops_warrants():
    from datetime import datetime
    from src.common import VN_TZ
    ts = datetime(2026, 11, 16, 9, 5, tzinfo=VN_TZ)
    df = build_book([
        (ts, {"symbol": "HPG", "stockType": "ST", "exchangeCode": "HOSE", "bidPrice1": 21000, "askPrice1": 21050}),
        (ts, {"symbol": "SHS", "stockType": "ST", "exchangeCode": "HNX", "bidPrice1": 15000, "askPrice1": 15100}),
        (ts, {"symbol": "CHPG2501", "stockType": "CW", "exchangeCode": "HOSE", "bidPrice1": 500, "askPrice1": 510}),
    ])
    assert set(df["symbol"]) == {"HPG", "SHS"}
    row = df.set_index("symbol")
    assert row.loc["HPG", "session"] == "ATO" and row.loc["SHS", "session"] == "LO"


def test_compact_row_keeps_null_levels():
    r = compact_row({"symbol": "HPG", "askPrice1": None, "issuerName": "bỏ đi", "bidPrice1": 21000})
    assert r == {"symbol": "HPG", "askPrice1": None, "bidPrice1": 21000}


def _snap(ts, rows):
    return json.dumps({"recv_ts": ts, "source": "ssi.stream", "rows": rows})


def test_last_line_and_intraday_sampling(tmp_path):
    day = tmp_path / "2026-11-16"
    day.mkdir()
    rows = [{"symbol": "HPG", "stockType": "ST", "exchangeCode": "HOSE", "bidPrice1": "21000.0", "bidVol1": 100,
             "askPrice1": "21050.0", "askVol1": 100},
            {"symbol": "SHS", "stockType": "ST", "exchangeCode": "HNX", "bidPrice1": 15000, "bidVol1": 100,
             "askPrice1": 15100, "askVol1": 100}]
    lines = [_snap(f"2026-11-16T10:00:{s:02d}+07:00", rows) for s in (0, 15, 30, 45)]
    lines.append(_snap("2026-11-16T10:01:00+07:00", rows))
    lines.append('{"recv_ts": "2026-11-16T10:01:15+07:00", "rows": [{"symbol": "HP')  # dòng đang ghi dở
    (day / "rest_snapshots.jsonl").write_text("\n".join(lines), encoding="utf-8")

    df, src = D.load("2026-11-16", tmp_path)
    assert "trong phiên" in src and set(df["symbol"]) == {"HPG", "SHS"}
    assert str(df["recv_ts"].max()).startswith("2026-11-16 10:01:00")

    raw = D.intraday_from_rest(day / "rest_snapshots.jsonl", step_s=60)
    assert raw["recv_ts"].nunique() == 2  # 10:00:00 và 10:01:00 (lấy mẫu 1 ảnh/phút)
    intra = D.intraday(raw)
    shs = intra[intra["symbol"] == "SHS"].iloc[0]
    assert shs["exchange"] == "HNX"


def test_market_gzip_writer_latest_and_truncated_tail(tmp_path, monkeypatch):
    from datetime import datetime
    from src.common import VN_TZ
    from src.ssi_api import storage

    monkeypatch.setattr(storage, "now_vn", lambda: datetime(2026, 11, 16, 10, 0, tzinfo=VN_TZ))
    w = storage.GzipMemberWriter(tmp_path, "market_snapshots.jsonl.gz", "latest_market.json")
    row = {"symbol": "SHS", "exchangeCode": "HNX", "bidPrice1": 15000, "bidVol1": 100, "askPrice1": 15100,
           "askVol1": 100}
    for minute in (0, 1, 2):
        w.write({"recv_ts": f"2026-11-16T10:0{minute}:00+07:00", "rows": [row]})
    day = tmp_path / "2026-11-16"
    # VN30 dày hơn ở file riêng
    (day / "rest_snapshots.jsonl").write_text(_snap("2026-11-16T10:02:30+07:00", [
        {"symbol": "HPG", "stockType": "ST", "exchangeCode": "HOSE", "bidPrice1": 21000, "bidVol1": 100,
         "askPrice1": 21050, "askVol1": 100}]), encoding="utf-8")

    df, src = D.load("2026-11-16", tmp_path)
    assert set(df["symbol"]) == {"SHS", "HPG"} and "toàn thị trường" in src and "VN30" in src
    assert D.has_data("2026-11-16", tmp_path)
    assert D.quality(day)["market_snapshots"] == 3

    with open(day / "market_snapshots.jsonl.gz", "ab") as fh:  # bộ ghi đang ghi dở member cuối
        fh.write(b"\x1f\x8b\x08\x00garbage")
    intra = D.intraday_day("2026-11-16", tmp_path)
    assert set(intra["symbol"]) == {"SHS", "HPG"}  # vẫn đọc được phần trước, không văng lỗi


def test_spread_ticks_uses_exchange_tick(tmp_path):
    day = tmp_path / "2026-11-16"
    day.mkdir()
    rows = [{"symbol": "SHS", "stockType": "ST", "exchangeCode": "HNX", "bidPrice1": 15000, "bidVol1": 100,
             "askPrice1": 15100, "askVol1": 100}]
    (day / "rest_snapshots.jsonl").write_text(_snap("2026-11-16T10:00:00+07:00", rows), encoding="utf-8")
    df, _ = D.load("2026-11-16", tmp_path)
    m = D.snapshot_metrics(df)
    assert m.loc["SHS", "spread_ticks"] == 1  # HNX bước giá 100đ -> 100đ chênh = 1 bước (HOSE sẽ ra 2 bước)
    assert D.filter_universe(m, "HNX", []).index.tolist() == ["SHS"]
    assert D.filter_universe(m, "HOSE", []).empty
