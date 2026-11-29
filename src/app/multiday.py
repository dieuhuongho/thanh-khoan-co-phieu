"""So sánh thanh khoản QUA NHIỀU PHIÊN: tóm tắt mỗi phiên theo từng mã rồi gộp lại."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.app import data as D
from src.common import ROOT
from src.finance.liquidity import add_book_metrics, simulate_market_order

SUMMARY_DIR = ROOT / "data_clean" / "daily"
SUMMARY_VERSION = 2  # tăng khi đổi cách tính để bỏ bộ đệm cũ
NOTIONALS = [100e6, 500e6, 1e9, 5e9, 10e9]
COST_EVERY = "15min"


def _tag(q: float) -> str:
    return f"{int(q / 1e6)}tr"


def finished(day: str, base: Path = D.DATA_DIR) -> bool:
    """Phiên đã kết thúc: bộ ghi đã lưu eod.json lúc dừng."""
    return (base / day / "eod.json").exists()


def _raw_day(folder: Path) -> pd.DataFrame:
    """Ảnh sổ lệnh 1 phút trong giờ khớp lệnh liên tục; ưu tiên file toàn thị trường."""
    for name in ("market_snapshots.jsonl.gz", "rest_snapshots.jsonl"):
        p = folder / name
        if p.exists():
            raw = D.intraday_from_rest(p, step_s=50.0)  # ảnh cách nhau ~60 s (có lệch nhỏ): 50 s để không bỏ sót
            if not raw.empty:
                return raw[raw["session"] == "LO"].copy()
    return pd.DataFrame()


def _costs(m: pd.DataFrame) -> pd.DataFrame:
    """Chi phí bán/mua ngay mỗi mức giá trị lệnh cho từng dòng (mã, thời điểm). Dùng mảng numpy cho nhanh."""
    out = {}
    mids = m["mid"].to_numpy()
    for side, book in (("sell", "bid"), ("buy", "ask")):
        px = m[[f"{book}Price{i}" for i in (1, 2, 3)]].to_numpy(dtype=float)
        vo = m[[f"{book}Vol{i}" for i in (1, 2, 3)]].to_numpy(dtype=float)
        for q in NOTIONALS:
            cost = np.full(len(m), np.nan)
            full = np.zeros(len(m), dtype=bool)
            for i in range(len(m)):
                if not (mids[i] > 0):
                    continue
                f = simulate_market_order(list(zip(px[i], vo[i])), q, mids[i])
                cost[i], full[i] = f.cost_bps, f.fully_filled
            out[f"cost_{side}_{_tag(q)}"] = cost
            out[f"full_{side}_{_tag(q)}"] = full
    return pd.DataFrame(out, index=m.index)


def summarize(raw: pd.DataFrame) -> pd.DataFrame:
    """Tóm tắt một phiên theo mã (index = mã)."""
    if raw.empty:
        return pd.DataFrame()
    m = add_book_metrics(raw.reset_index(drop=True))
    m["t"] = pd.to_datetime(m["recv_ts"]).dt.floor("1min")
    g = m.groupby("symbol")
    out = pd.DataFrame({
        "exchange": g["exchange"].first(),
        "minutes": g["t"].nunique(),
        "spread_bps": g["spread_bps"].median(),
        "depth_bid_vnd": g["depth_bid_vnd"].median(),
        "depth_ask_vnd": g["depth_ask_vnd"].median(),
        "one_sided_pct": g["mid"].apply(lambda s: s.isna().mean() * 100),
    })
    # chi phí: 1 ảnh mỗi 15 phút cho mỗi mã (đủ đại diện, nhẹ hơn 15 lần so với đo từng phút)
    sample = m.assign(b=m["t"].dt.floor(COST_EVERY)).sort_values("t").groupby(["symbol", "b"]).head(1)
    c = pd.concat([sample[["symbol", "mid"]], _costs(sample)], axis=1)
    two = c[c["mid"] > 0]
    gc = two.groupby("symbol")
    for side in ("sell", "buy"):
        for q in NOTIONALS:
            t = _tag(q)
            out[f"cost_{side}_{t}"] = gc[f"cost_{side}_{t}"].median()
            out[f"notfull_{side}_{t}"] = gc[f"full_{side}_{t}"].apply(lambda s: (~s).mean() * 100)
    return out


def day_summary(day: str, base: Path = D.DATA_DIR, cache_dir: Path = SUMMARY_DIR) -> pd.DataFrame:
    """Tóm tắt phiên `day` (đọc từ bộ đệm nếu đã có). Phiên chưa kết thúc -> bảng rỗng."""
    if not finished(day, base):
        return pd.DataFrame()
    cache = cache_dir / f"{day}_v{SUMMARY_VERSION}.csv.gz"
    eod = base / day / "eod.json"
    if cache.exists() and cache.stat().st_mtime >= eod.stat().st_mtime:
        return pd.read_csv(cache, index_col="symbol")
    s = summarize(_raw_day(base / day))
    if not s.empty:
        cache_dir.mkdir(parents=True, exist_ok=True)
        s.rename_axis("symbol").to_csv(cache)
    return s


def panel(summaries: dict[str, pd.DataFrame], syms: list[str], side: str, notional: float) -> pd.DataFrame:
    """Bảng dài (ngày, mã) với các chỉ số đã chọn theo chiều mua/bán và mức lệnh, để vẽ theo thời gian."""
    t = _tag(notional)
    rows = []
    for day, s in sorted(summaries.items()):
        for sym in syms:
            if s.empty or sym not in s.index:
                continue
            r = s.loc[sym]
            rows.append({"day": day, "symbol": sym, "cost_bps": r.get(f"cost_{side}_{t}", np.nan),
                         "notfull_pct": r.get(f"notfull_{side}_{t}", np.nan), "spread_bps": r["spread_bps"],
                         "depth_vnd": r["depth_bid_vnd"] if side == "sell" else r["depth_ask_vnd"],
                         "one_sided_pct": r["one_sided_pct"]})
    return pd.DataFrame(rows, columns=["day", "symbol", "cost_bps", "notfull_pct", "spread_bps", "depth_vnd",
                                       "one_sided_pct"])


def summary_table(p: pd.DataFrame, syms: list[str], side: str, amount_label: str) -> pd.DataFrame:
    """Bảng gộp nhiều phiên cùng định dạng với data.compare_table (metric, better, <mã>, <mã>_full)."""
    verb = "bán" if side == "sell" else "mua"
    rows = []

    def add(label, better, fn):
        row = {"metric": label, "better": better}
        for s in syms:
            v = p.loc[p["symbol"] == s]
            row[s] = fn(v) if not v.empty else np.nan
            row[f"{s}_full"] = True
        rows.append(row)

    add("Số phiên có dữ liệu", "", lambda v: float(len(v)))
    add(f"Chi phí {verb} {amount_label}: trung vị các phiên (bps)", "low", lambda v: v["cost_bps"].median())
    add(f"Chi phí {verb} {amount_label}: phiên tốt nhất (bps)", "low", lambda v: v["cost_bps"].min())
    add(f"Chi phí {verb} {amount_label}: phiên kém nhất (bps)", "low", lambda v: v["cost_bps"].max())
    add("Độ dao động chi phí giữa các phiên (bps)", "low",
        lambda v: v["cost_bps"].std() if v["cost_bps"].notna().sum() >= 2 else np.nan)
    add("Spread trung vị các phiên (bps)", "low", lambda v: v["spread_bps"].median())
    add(f"Độ sâu phía {'mua' if side == 'sell' else 'bán'} trung vị (tỷ)", "high", lambda v: v["depth_vnd"].median() / 1e9)
    add(f"% thời gian 3 mức không đủ chỗ cho {amount_label}", "low", lambda v: v["notfull_pct"].mean())
    add("% thời gian sổ lệnh một phía", "low", lambda v: v["one_sided_pct"].mean())
    return pd.DataFrame(rows)


def costed(q: float) -> bool:
    return any(math.isclose(q, n) for n in NOTIONALS)
