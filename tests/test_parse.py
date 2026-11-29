import json
import math
from datetime import datetime, time

from src.common import VN_TZ
from src.data.parse import build_book, load_day, session_from_clock, to_float


def at(h, m, s=0):
    return datetime(2026, 11, 13, h, m, s, tzinfo=VN_TZ)


def test_to_float_handles_strings_and_session_markers():
    assert to_float("29750.0") == 29750.0
    assert to_float(31900) == 31900.0
    assert math.isnan(to_float("ATO"))
    assert math.isnan(to_float(None))


def test_session_from_clock():
    assert session_from_clock(time(9, 5)) == "ATO"
    assert session_from_clock(time(10, 0)) == "LO"
    assert session_from_clock(time(12, 0)) == "BREAK"
    assert session_from_clock(time(14, 35)) == "ATC"


def test_partial_updates_are_merged_and_duplicates_dropped():
    df = build_book(iter([
        (at(10, 0, 1), {"symbol": "HPG", "bidPrice1": "29750.0", "bidVol1": 100, "askPrice1": "29800.0", "askVol1": 200}),
        (at(10, 0, 2), {"symbol": "HPG", "askVol1": 150}),          # chỉ gửi trường thay đổi
        (at(10, 0, 3), {"symbol": "HPG", "askVol1": 150}),          # trùng lặp
        (at(10, 0, 4), {"symbol": "HPG", "askPrice1": None}),       # mức bán trống
        (at(10, 0, 5), {"x": 1}),                                   # dòng không có mã: bỏ qua
    ]))
    assert len(df) == 3
    assert df.loc[1, "bidPrice1"] == 29750.0 and df.loc[1, "askVol1"] == 150
    assert (df["session"] == "LO").all()
    assert df.loc[2, "one_sided"] and not df.loc[0, "one_sided"]


def test_load_day_reads_snapshots_and_skips_event_lines(tmp_path):
    rows = [{"symbol": "ACB", "bidPrice1": "26150.0", "bidVol1": 8700, "askPrice1": "26200.0", "askVol1": 22400},
            {"symbol": "HPG", "bidPrice1": "ATC", "bidVol1": 0, "askPrice1": "29800.0", "askVol1": 4000}]
    (tmp_path / "rest_snapshots.jsonl").write_text("\n".join([
        json.dumps({"recv_ts": "2026-11-13T09:20:00+07:00", "rows": rows}),
        json.dumps({"recv_ts": "2026-11-13T09:20:05+07:00", "event": "rest_error"}),
        json.dumps({"recv_ts": "2026-11-13T09:20:10+07:00", "rows": rows}),
    ]), encoding="utf-8")
    df = load_day(tmp_path)
    assert len(df) == 2  # ảnh thứ 2 trùng y ảnh 1 -> bị loại
    acb = df[df["symbol"] == "ACB"].iloc[0]
    assert acb["bidPrice1"] == 26150.0 and acb["session"] == "LO"
    assert df[df["symbol"] == "HPG"].iloc[0]["one_sided"]  # "ATC" -> NaN -> một bên trống
    assert load_day(tmp_path / "khong_co").empty


def test_crossed_book_flagged():
    df = build_book(iter([(at(9, 10), {"symbol": "ACB", "bidPrice1": 26300, "askPrice1": 26250})]))
    assert df.loc[0, "crossed"]
    assert df.loc[0, "session"] == "ATO"
