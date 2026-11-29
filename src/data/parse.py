"""Chuẩn hóa ảnh chụp sổ lệnh thô (rest_snapshots.jsonl, market_snapshots.jsonl.gz...) thành bảng sổ lệnh sạch."""
from __future__ import annotations

import json
import math
from datetime import datetime, time
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from src.finance import market as _market

LEVELS = (1, 2, 3)
BOOK_FIELDS = [f"{side}{kind}{i}" for i in LEVELS for side in ("bid", "ask") for kind in ("Price", "Vol")]
STOCK_FIELDS = BOOK_FIELDS + [
    "refPrice", "ceilingPrice", "floorPrice", "closePrice", "closeVol",
    "openPrice", "highPrice", "lowPrice", "averagePrice",
    "totalTradingVolume", "totalTradingValue",
    "foreignBuyValue", "foreignSellValue", "foreignNetValue", "foreignRemain", "foreignRoom",
]


def to_float(x: Any) -> float:
    """'29750.0' -> 29750.0 ; 'ATO'/'ATC'/''/None -> NaN."""
    if x is None or isinstance(x, bool):
        return math.nan
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return math.nan


def session_from_clock(t: time, exchange: str | None = "HOSE") -> str:
    """Khung giờ theo sàn (ATO/LO/ATC/BREAK...). Xem src/finance/market.py."""
    return _market.session_from_clock(t, exchange)


def build_book(payloads: Iterator[tuple[datetime, dict]]) -> pd.DataFrame:
    """Gộp các dòng (thời điểm, dòng sổ lệnh của một mã) thành chuỗi trạng thái sổ lệnh đầy đủ theo từng mã."""
    state: dict[str, dict] = {}
    exch: dict[str, str | None] = {}
    rows: list[dict] = []
    for ts, p in payloads:
        sym = p.get("symbol")
        if not sym:
            continue
        # bỏ chứng quyền/ETF/trái phiếu nếu dòng có ghi loại chứng khoán
        if str(p.get("stockType") or "ST").upper() not in ("ST", ""):
            continue
        if sym not in exch or exch[sym] is None:
            exch[sym] = _market.normalize_exchange(p)
        st = state.setdefault(sym, {f: math.nan for f in STOCK_FIELDS})
        for f in STOCK_FIELDS:
            if f in p:  # có mặt (kể cả null) mới cập nhật
                st[f] = to_float(p[f])
        ex = exch[sym]
        rows.append({"recv_ts": ts, "symbol": sym, "exchange": ex or "HOSE",
                     "session": session_from_clock(ts.time(), ex), **st})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # loại trạng thái trùng lặp liên tiếp của cùng một mã
    # (NaN != NaN nên thay NaN bằng giá trị canh gác trước khi so sánh)
    vals = df[STOCK_FIELDS].fillna(-1.0)
    dup = vals.eq(vals.groupby(df["symbol"]).shift()).all(axis=1)
    df = df.loc[~dup].reset_index(drop=True)
    df["one_sided"] = df["bidPrice1"].isna() | df["askPrice1"].isna()
    df["crossed"] = (~df["one_sided"]) & (df["bidPrice1"] >= df["askPrice1"])
    return df


def iter_rest_payloads(path: Path) -> Iterator[tuple[datetime, dict]]:
    """Đọc rest_snapshots.jsonl: mỗi dòng là 1 ảnh chụp nhiều mã -> trả từng mã kèm thời điểm chụp."""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            rows = rec.get("rows")
            if not isinstance(rows, list):
                continue  # dòng sự kiện (lỗi, kết nối...) không phải ảnh chụp
            ts = datetime.fromisoformat(rec["recv_ts"])
            for row in rows:
                if isinstance(row, dict) and row.get("symbol"):
                    yield ts, row


def load_day(day_dir: Path) -> pd.DataFrame:
    """Toàn bộ chuỗi ảnh VN30 của một ngày (rest_snapshots.jsonl) thành bảng sổ lệnh."""
    rest_path = day_dir / "rest_snapshots.jsonl"
    return build_book(iter_rest_payloads(rest_path)) if rest_path.exists() else pd.DataFrame()
