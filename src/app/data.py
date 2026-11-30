"""Lớp dữ liệu cho dashboard: đọc data_raw, tính chỉ số, KHÔNG chứa code giao diện."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src.analytics.sanity import invariant_results, latest_per_symbol, load_any
from src.data.parse import build_book
from src.finance.liquidity import add_book_metrics, book_levels, simulate_market_order
from src.common import ROOT, VN_TZ

DATA_DIR = ROOT / "data_raw"
LIVE_MAX_AGE_S = 120  # ảnh mới nhất dưới 2 phút -> coi là "đang cập nhật"


def available_days(base: Path = DATA_DIR) -> list[str]:
    """Các ngày có thư mục dữ liệu, mới nhất trước."""
    if not base.exists():
        return []
    return sorted((p.name for p in base.iterdir() if p.is_dir()), reverse=True)


def has_data(day: str, base: Path = DATA_DIR) -> bool:
    """Ngày có sổ lệnh đọc được không (kiểm tra nhanh, không đọc toàn bộ file)."""
    folder = base / day
    if (folder / "eod.json").exists() or (folder / "latest_market.json").exists() or has_history(day, base):
        return True
    rest = folder / "rest_snapshots.jsonl"
    if rest.exists():
        with open(rest, encoding="utf-8") as fh:
            if any('"rows"' in line for line in fh):
                return True
    ws = folder / "stream.jsonl"
    if ws.exists():
        with open(ws, encoding="utf-8") as fh:
            if any('"symbol"' in line and '"msg"' in line for line in fh):
                return True
    return False


def vn30_list(day: str, base: Path = DATA_DIR) -> list[str]:
    """Danh sách VN30 của ngày: vn30.json (bộ ghi lưu) > eod.json > định dạng eod cũ (chỉ có VN30)."""
    import json
    folder = base / day
    if (folder / "vn30.json").exists():
        return json.loads((folder / "vn30.json").read_text(encoding="utf-8"))
    eod = folder / "eod.json"
    if eod.exists():
        d = json.loads(eod.read_text(encoding="utf-8"))
        if d.get("vn30"):
            return list(d["vn30"])
        return [r["symbol"] for r in d.get("vn30_stocks", []) if r.get("symbol")]
    return []


UNIVERSES = ["VN30", "HOSE", "HNX", "UPCOM", "Tất cả"]


def filter_universe(m: pd.DataFrame, universe: str, vn30: list[str]) -> pd.DataFrame:
    if universe == "VN30":
        return m[m.index.isin(vn30)]
    if universe in ("HOSE", "HNX", "UPCOM") and "exchange" in m:
        return m[m["exchange"] == universe]
    return m


def _last_rest_line(path: Path, chunk: int = 1 << 20) -> str | None:
    """Đọc dòng ảnh chụp cuối cùng (có '"rows"') mà không đọc cả file (file toàn thị trường có thể vài trăm MB)."""
    with open(path, "rb") as fh:
        fh.seek(0, 2)
        end = fh.tell()
        buf = b""
        pos = end
        while pos > 0:
            step = min(chunk, pos)
            pos -= step
            fh.seek(pos)
            buf = fh.read(step) + buf
            lines = buf.split(b"\n")
            # dòng đầu có thể bị cắt dở nếu chưa tới đầu file -> bỏ qua nó
            for raw in reversed(lines[1:] if pos > 0 else lines):
                if b'"rows"' in raw:
                    try:
                        json.loads(raw)
                        return raw.decode("utf-8")
                    except ValueError:
                        continue  # dòng đang ghi dở
            buf = lines[0] if pos > 0 else b""
    return None


def _book_from_line(line: str) -> pd.DataFrame:
    rec = json.loads(line)
    ts = datetime.fromisoformat(rec["recv_ts"])
    return build_book((ts, r) for r in rec.get("rows") or [] if isinstance(r, dict) and r.get("symbol"))


def load(day: str, base: Path = DATA_DIR) -> tuple[pd.DataFrame, str]:
    """Ảnh sổ lệnh MỚI NHẤT của ngày."""
    folder = base / day
    parts, sources = [], []
    latest = folder / "latest_market.json"
    if latest.exists():
        try:
            df = _book_from_line(latest.read_text(encoding="utf-8"))
            if not df.empty:
                parts.append(df)
                sources.append("toàn thị trường (60 giây)")
        except (ValueError, KeyError):
            pass
    rest = folder / "rest_snapshots.jsonl"
    if rest.exists():
        line = _last_rest_line(rest)
        if line:
            df = _book_from_line(line)
            if not df.empty:
                parts.append(df)
                sources.append("VN30 (5 giây)")
    if parts:
        df = apply_master(pd.concat(parts, ignore_index=True), folder)
        return df, "Ảnh sổ lệnh trong phiên: " + " + ".join(sources)
    return load_any(folder)


def apply_master(df: pd.DataFrame, folder: Path) -> pd.DataFrame:
    """Bù giá tham chiếu/trần/sàn từ master.json cho các dòng còn thiếu (SSI chưa công bố lúc bộ ghi khởi động)."""
    p = folder / "master.json"
    if df.empty or not p.exists():
        return df
    try:
        mm = pd.DataFrame.from_dict(json.loads(p.read_text(encoding="utf-8"))["symbols"], orient="index")
    except (ValueError, KeyError, OSError):
        return df
    df = df.copy()
    for col in ("ceilingPrice", "floorPrice", "refPrice"):
        if col not in mm:
            continue
        fill = df["symbol"].map(mm[col])
        cur = pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(np.nan, index=df.index)
        df[col] = cur.where(cur > 0, fill)
    return df


FIELDS_INTRADAY = ["bidPrice1", "bidVol1", "bidPrice2", "bidVol2", "bidPrice3", "bidVol3",
                   "askPrice1", "askVol1", "askPrice2", "askVol2", "askPrice3", "askVol3"]


def intraday_from_rest(path: Path, step_s: float = 60.0) -> pd.DataFrame:
    """Lấy mẫu 1 ảnh mỗi `step_s` giây từ rest_snapshots.jsonl, chỉ giữ các cột sổ lệnh."""
    import gzip

    opener = gzip.open if str(path).endswith(".gz") else open

    def lines():
        """Đọc từng dòng; file .gz đang được bộ ghi nối thêm có thể cụt ở cuối -> dừng êm, giữ phần đã đọc."""
        try:
            with opener(path, "rt", encoding="utf-8") as fh:
                yield from fh
        except (EOFError, OSError):
            return

    return intraday_from_lines(lines(), step_s, {})


def intraday_from_lines(lines, step_s: float, state: dict) -> pd.DataFrame:
    """Như intraday_from_rest nhưng nhận từng dòng; `state` nhớ mốc lấy mẫu để lần sau đọc tiếp phần mới."""
    from src.finance.market import is_stock, normalize_exchange, session_from_clock

    rows = []
    exch_cache: dict[str, str] = state.setdefault("exchange", {})
    for line in lines:
        if '"rows"' not in line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        ts = datetime.fromisoformat(rec["recv_ts"])
        state["seen"] = ts
        last_kept = state.get("kept")
        if last_kept is not None and (ts - last_kept).total_seconds() < step_s:
            continue
        state["kept"] = ts
        for r in rec.get("rows") or []:
            if not isinstance(r, dict) or not r.get("symbol"):
                continue
            if r.get("stockType") not in (None, "", "ST") and not is_stock(r):
                continue
            sym = r["symbol"]
            if sym not in exch_cache:
                exch_cache[sym] = normalize_exchange(r) or "HOSE"
            rows.append([ts, sym, exch_cache[sym]] + [r.get(f) for f in FIELDS_INTRADAY])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["recv_ts", "symbol", "exchange"] + FIELDS_INTRADAY)
    for f in FIELDS_INTRADAY:  # "29750.0" -> 29750 ; "ATO"/"ATC"/None -> NaN
        df[f] = pd.to_numeric(df[f], errors="coerce")
    times = pd.to_datetime(df["recv_ts"])
    df["session"] = [session_from_clock(t.time(), e) for t, e in zip(times, df["exchange"])]
    return df


def intraday_day(day: str, base: Path = DATA_DIR) -> pd.DataFrame:
    folder = base / day
    parts = []
    for name in ("market_snapshots.jsonl.gz", "rest_snapshots.jsonl"):  # toàn thị trường + VN30 (lấy mẫu 1 phút)
        p = folder / name
        if p.exists():
            part = intraday_from_rest(p)
            if not part.empty:
                parts.append(part)
    if parts:
        raw = pd.concat(parts, ignore_index=True)
    else:
        raw, _ = load_any(folder)  # WebSocket (VN30) hoặc ảnh cuối ngày
    return intraday(raw)  # gộp trung vị theo (mã, phút) nên VN30 có ở cả 2 nguồn cũng không bị đếm đôi


def snapshot_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Ảnh sổ lệnh mới nhất của từng mã + chỉ số (index = mã)."""
    return add_book_metrics(latest_per_symbol(df).reset_index()).set_index("symbol")


def exit_cost(m: pd.DataFrame, notional: float, side: str = "sell") -> pd.DataFrame:
    """Chi phí thoát/vào hàng ngay `notional` VND cho từng mã."""
    book_side = "bid" if side == "sell" else "ask"
    rows = []
    for sym, r in m.iterrows():
        if not r["mid"] > 0:
            rows.append({"symbol": sym, "cost_bps": np.nan, "cost_vnd": np.nan, "filled_vnd": 0.0, "full": False})
            continue
        f = simulate_market_order(book_levels(r, book_side), notional, r["mid"])
        cost_vnd = f.cost_bps / 1e4 * f.filled_value if not math.isnan(f.cost_bps) else np.nan
        rows.append({"symbol": sym, "cost_bps": f.cost_bps, "cost_vnd": cost_vnd,
                     "filled_vnd": f.filled_value, "full": f.fully_filled})
    out = pd.DataFrame(rows).set_index("symbol")
    # Phân nhóm theo TAM PHÂN VỊ trong rổ tại thời điểm xem (ngưỡng do dữ liệu quyết định, không đặt tùy ý).
    # Mã không đủ chỗ trong 3 mức luôn xếp nhóm rủi ro cao vì chi phí thật còn cao hơn con số tính được.
    valid = out["cost_bps"].dropna()
    if len(valid) >= 3:
        q1, q2 = valid.quantile([1 / 3, 2 / 3])
        out["tier"] = np.select([out["cost_bps"] <= q1, out["cost_bps"] <= q2], ["Tốt", "Trung bình"], "Rủi ro")
    else:
        out["tier"] = "Trung bình"
    out.loc[~out["full"] & out["cost_bps"].notna(), "tier"] = "Rủi ro"
    out.loc[out["cost_bps"].isna(), "tier"] = "Không đo được"
    return out


ALERT_MIN_OBS = 30  # mã cần >= 30 phút dữ liệu trong ngày thì P90 riêng mới đủ tin cậy


def _vnd_short(v: float) -> str:
    """1.5e9 -> '1,5 tỷ' ; 2.5e8 -> '250 triệu' ; 3.2e6 -> '3,2 triệu'."""
    if v >= 1e9:
        s = f"{v / 1e9:,.1f}".rstrip("0").rstrip(".") + " tỷ"
    elif v >= 1e6:
        s = f"{v / 1e6:,.1f}".rstrip("0").rstrip(".") + " triệu"
    else:
        s = f"{v:,.0f} đ"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def alerts(view: pd.DataFrame, intra: pd.DataFrame, notional: float, side: str = "sell") -> pd.DataFrame:
    """Cảnh báo thanh khoản, mỗi loại có ngưỡng có cơ sở (không đặt tùy ý)"""
    rows = []
    if not intra.empty and not view.empty:
        g = intra[intra["symbol"].isin(view.index)].groupby("symbol")["spread_bps"]
        stats = pd.DataFrame({"n": g.count(), "p90": g.quantile(.90)})
        stats = stats[stats["n"] >= ALERT_MIN_OBS]
        cur = view["spread_bps"].reindex(stats.index)
        hit = stats[cur > stats["p90"]]
        for sym, s in hit.iterrows():
            now = cur[sym]
            rows.append({"symbol": sym, "kind": "Spread bất thường", "score": now / s["p90"],
                         "reason": f"spread {now:,.1f} bps > P90 trong ngày {s['p90']:,.1f} bps"})
    opp_price = "bidPrice1" if side == "sell" else "askPrice1"
    who = "người mua" if side == "sell" else "người bán"
    for sym, r in view.iterrows():
        ref_ok = r.get("closePrice", 0) and r.get("closePrice", 0) > 0
        if not (r.get(opp_price, 0) > 0):
            at = ""
            if ref_ok and r.get("ceilingPrice") and r["closePrice"] >= r["ceilingPrice"]:
                at = " · đang giá trần"
            elif ref_ok and r.get("floorPrice") and r["closePrice"] <= r["floorPrice"]:
                at = " · đang giá sàn"
            rows.append({"symbol": sym, "kind": "Khóa thanh khoản", "score": 1.0,
                         "reason": f"không có {who} trong sổ lệnh{at}"})
        elif r.get("cost_bps") == r.get("cost_bps") and not r.get("full", True):  # cost_bps không NaN
            share = r["filled_vnd"] / notional if notional else 0.0
            pct = f"{share:.0%}" if share >= .01 else "<1%"
            rows.append({"symbol": sym, "kind": "Không đủ chỗ", "score": 1 - share,
                         "reason": f"3 mức giá chỉ khớp {_vnd_short(r['filled_vnd'])} / {_vnd_short(notional)} ({pct})"})
    if not rows:
        return pd.DataFrame(columns=["symbol", "exchange", "kind", "reason", "score"])
    out = pd.DataFrame(rows)
    out["exchange"] = out["symbol"].map(view["exchange"]) if "exchange" in view else "HOSE"
    return out.sort_values(["kind", "score"], ascending=[True, False]).reset_index(drop=True)


# ------------------------------------------------------------------ so sánh một mã với thị trường / với mã khác
def trading_value(view: pd.DataFrame) -> pd.Series:
    """Giá trị khớp trong ngày (đồng): dùng totalTradingValue, thiếu thì giá khớp x khối lượng khớp."""
    tv = pd.to_numeric(view["totalTradingValue"], errors="coerce") if "totalTradingValue" in view \
        else pd.Series(np.nan, index=view.index)
    if "closePrice" in view and "totalTradingVolume" in view:
        alt = pd.to_numeric(view["closePrice"], errors="coerce") * pd.to_numeric(view["totalTradingVolume"],
                                                                                errors="coerce")
        tv = tv.where(tv > 0, alt)
    return tv.fillna(0.0)


def _rank_keys(view: pd.DataFrame, side: str) -> dict[str, pd.Series]:
    """Khóa xếp hạng, NHỎ HƠN = THANH KHOẢN TỐT HƠN. Mã không đo được xếp cuối (không coi là tốt)."""
    depth = view["depth_bid_vnd"] if side == "sell" else view["depth_ask_vnd"]
    keys = {"spread": view["spread_bps"].fillna(np.inf), "depth": -depth.fillna(0.0)}
    if "cost_bps" in view:
        # mã không đủ chỗ trong 3 mức: chi phí chỉ là cận dưới -> luôn xếp sau mọi mã đủ chỗ
        penalty = np.where(view["full"].fillna(False).astype(bool), 0.0, 1e6)
        keys["cost"] = (view["cost_bps"] + penalty).fillna(np.inf)
    return keys


def _better_share(key: pd.Series, sym: str, members: pd.Index) -> float:
    """Tỷ lệ mã trong nhóm (trừ chính nó) kém hơn `sym`; hòa tính một nửa."""
    others = key.reindex(members.drop(sym, errors="ignore"))
    if others.empty:
        return float("nan")
    me = key[sym]
    return float(((others > me).sum() + .5 * (others == me).sum()) / len(others))


def percentile_ranks(view: pd.DataFrame, sym: str, side: str = "sell") -> dict:
    """Vị trí của `sym` so với (1) cùng sàn và (2) nhóm cùng quy mô (cùng sàn, cùng 1/5 giá trị khớp)."""
    if sym not in view.index:
        return {}
    exch = view["exchange"] if "exchange" in view else pd.Series("HOSE", index=view.index)
    same_ex = view.index[exch == exch[sym]]
    tv = trading_value(view).reindex(same_ex)
    peers = pd.Index([])
    if tv[sym] > 0 and len(same_ex) >= 10:
        bucket = pd.qcut(tv.rank(method="first"), 5, labels=False)
        peers = same_ex[(bucket == bucket[sym]).to_numpy()]
    out: dict = {"exchange_name": str(exch[sym]), "n_exchange": int(len(same_ex)), "n_peers": int(len(peers))}
    for name, key in _rank_keys(view, side).items():
        out[name] = {"exchange": _better_share(key, sym, same_ex),
                     "peers": _better_share(key, sym, peers) if len(peers) > 1 else float("nan")}
    return out


def auto_peers(view: pd.DataFrame, sym: str, k: int = 4) -> list[str]:
    """k mã cùng sàn có giá trị khớp gần `sym` nhất (theo log) và có sổ lệnh hai phía: để so sánh mặc định."""
    if sym not in view.index:
        return []
    exch = view["exchange"] if "exchange" in view else pd.Series("HOSE", index=view.index)
    tv = trading_value(view)
    cand = view.index[(exch == exch[sym]) & view["spread_bps"].notna() & (tv > 0) & (view.index != sym)]
    if cand.empty:
        return []
    me = np.log(max(tv[sym], 1.0))
    dist = (np.log(tv[cand].clip(lower=1.0)) - me).abs()
    return list(dist.sort_values().index[:k])


CURVE_NOTIONALS = np.geomspace(20e6, 20e9, 46)  # 20 triệu -> 20 tỷ, chia đều theo thang log


def cost_curve(r: pd.Series, side: str = "sell", notionals=CURVE_NOTIONALS) -> pd.DataFrame:
    """Chi phí (bps) khi mua/bán ngay từng mức giá trị lệnh."""
    if not (r.get("mid", np.nan) > 0):
        return pd.DataFrame(columns=["notional", "cost_bps", "full"])
    levels = book_levels(r, "bid" if side == "sell" else "ask")
    rows = []
    for q in notionals:
        f = simulate_market_order(levels, float(q), r["mid"])
        if math.isnan(f.cost_bps):
            break
        rows.append({"notional": float(q), "cost_bps": f.cost_bps, "full": f.fully_filled})
        if not f.fully_filled:
            break
    return pd.DataFrame(rows, columns=["notional", "cost_bps", "full"])


COMPARE_NOTIONALS = [100e6, 1e9, 5e9]


def compare_table(view: pd.DataFrame, syms: list[str], intra: pd.DataFrame, side: str = "sell") -> pd.DataFrame:
    """Bảng so sánh: mỗi dòng một chỉ số, mỗi cột một mã."""
    verb = "bán" if side == "sell" else "mua"
    syms = [s for s in syms if s in view.index]
    v = view.loc[syms]
    rows: list[dict] = []

    def add(label, better, values, full=None):
        row = {"metric": label, "better": better}
        for i, s in enumerate(syms):
            row[s] = values[i]
            row[f"{s}_full"] = True if full is None else full[i]
        rows.append(row)

    add("Giá khớp", "", list(pd.to_numeric(v["closePrice"], errors="coerce")) if "closePrice" in v else [np.nan] * len(syms))
    add("Spread (bps)", "low", list(v["spread_bps"]))
    add("Spread (bước giá)", "low", list(v["spread_ticks"]))
    add("Độ sâu mua 3 mức (tỷ)", "high", list(v["depth_bid_vnd"] / 1e9))
    add("Độ sâu bán 3 mức (tỷ)", "high", list(v["depth_ask_vnd"] / 1e9))
    for q in COMPARE_NOTIONALS:
        c = exit_cost(v, q, side)
        add(f"Chi phí {verb} {_vnd_short(q)} (bps)", "low", list(c["cost_bps"]), list(c["full"]))
    add("Mất cân bằng mua-bán", "", list(v["imbalance"]))
    add("Giá trị khớp trong ngày (tỷ)", "high", list(trading_value(v) / 1e9))
    if not intra.empty:
        g = intra[intra["symbol"].isin(syms)].groupby("symbol")["spread_bps"]
        med = g.median()
        one = g.apply(lambda s: s.isna().mean() * 100)
        add("Spread trung vị trong ngày (bps)", "low", [med.get(s, np.nan) for s in syms])
        add("% thời gian sổ lệnh một phía", "low", [one.get(s, np.nan) for s in syms])
    return pd.DataFrame(rows)


def _history_path(day: str, base: Path = DATA_DIR) -> Path:
    return base / day / "ssi_history.json.gz"


def has_history(day: str, base: Path = DATA_DIR) -> bool:
    return _history_path(day, base).exists()


def load_history(day: str, base: Path = DATA_DIR) -> dict:
    """Đọc ssi_history.json.gz (nến 1 phút + tổng hợp ngày do src/ssi_api/history.py lưu)."""
    import gzip
    with gzip.open(_history_path(day, base), "rt", encoding="utf-8") as fh:
        return json.load(fh)


def history_table(hist: dict) -> pd.DataFrame:
    """Chỉ số ước tính từ nến cho từng mã (index = mã): Corwin–Schultz, Amihud, biến động, khối ngoại."""
    from src.finance.history import symbol_metrics

    rows = {}
    for sym, p in hist.get("symbols", {}).items():
        rows[sym] = {"exchange": p.get("board", "HOSE"), **symbol_metrics(p.get("m1") or [], p.get("daily"))}
    return pd.DataFrame.from_dict(rows, orient="index")


def history_filter(t: pd.DataFrame, universe: str, vn30: list[str]) -> pd.DataFrame:
    if universe == "VN30":
        return t[t.index.isin(vn30)]
    if universe in ("HOSE", "HNX", "UPCOM"):
        return t[t["exchange"] == universe]
    return t


def breadth(m: pd.DataFrame) -> dict:
    """Độ rộng thị trường từ giá khớp gần nhất so với tham chiếu/trần/sàn (chỉ mã đã có khớp lệnh)."""
    need = {"closePrice", "refPrice", "ceilingPrice", "floorPrice"}
    if not need.issubset(m.columns):
        return {"up": 0, "down": 0, "flat": 0, "ceil": 0, "floor": 0, "traded": 0, "value": 0.0}
    t = m[(m["closePrice"] > 0) & (m["refPrice"] > 0)]
    value = float(m["totalTradingValue"].fillna(0).sum()) if "totalTradingValue" in m else 0.0
    return {"up": int((t["closePrice"] > t["refPrice"]).sum()),
            "down": int((t["closePrice"] < t["refPrice"]).sum()),
            "flat": int((t["closePrice"] == t["refPrice"]).sum()),
            "ceil": int((t["closePrice"] >= t["ceilingPrice"]).sum()),
            "floor": int((t["closePrice"] <= t["floorPrice"]).sum()),
            "traded": int(len(t)), "value": value}


def walk_book(r: pd.Series, notional: float, side: str = "sell") -> pd.DataFrame:
    """Bảng khớp từng mức giá (để người dùng tự kiểm tra cách tính)."""
    book_side = "bid" if side == "sell" else "ask"
    remaining, rows = notional, []
    for i, (p, v) in enumerate(book_levels(r, book_side), 1):
        if not (p > 0 and v > 0):
            rows.append({"Mức": i, "Giá": np.nan, "KL chờ": np.nan, "KL khớp": 0, "Giá trị khớp": 0.0})
            continue
        take = min(v, math.floor(remaining / p)) if remaining >= p else 0
        remaining -= take * p
        rows.append({"Mức": i, "Giá": p, "KL chờ": v, "KL khớp": take, "Giá trị khớp": take * p})
    return pd.DataFrame(rows)


def intraday(df: pd.DataFrame, freq: str = "1min") -> pd.DataFrame:
    """Chỉ số theo phút trong giờ KHỚP LỆNH LIÊN TỤC (bỏ ATO/ATC/nghỉ trưa)."""
    if df.empty or "session" not in df:
        return pd.DataFrame()
    lo = df[df["session"] == "LO"]
    if lo.empty:
        return pd.DataFrame()
    m = add_book_metrics(lo)
    m["t"] = pd.to_datetime(m["recv_ts"]).dt.floor(freq)
    m["depth_vnd"] = m["depth_bid_vnd"] + m["depth_ask_vnd"]
    if "exchange" not in m:
        m["exchange"] = "HOSE"
    return (m.groupby(["symbol", "exchange", "t"])
             .agg(spread_bps=("spread_bps", "median"), depth_vnd=("depth_vnd", "median"),
                  imbalance=("imbalance", "median"))
             .reset_index())


@dataclass(frozen=True)
class Status:
    has_data: bool
    source: str
    last_ts: datetime | None
    age_s: float | None
    live: bool
    rows: int
    symbols: int

    @property
    def label(self) -> str:
        if not self.has_data:
            return "Chưa có dữ liệu"
        return "Đang cập nhật" if self.live else "Dữ liệu tĩnh"


def status(df: pd.DataFrame, source: str) -> Status:
    if df.empty:
        return Status(False, source, None, None, False, 0, 0)
    last = pd.to_datetime(df["recv_ts"]).max().to_pydatetime()
    age = (datetime.now(VN_TZ) - last).total_seconds()
    return Status(True, source, last, age, age <= LIVE_MAX_AGE_S, len(df), df["symbol"].nunique())


def quality(day_dir: Path) -> dict:
    """Thống kê chất lượng dữ liệu một ngày: số ảnh đã chụp và các sự cố bộ ghi ghi nhận (stream.jsonl)."""
    import gzip
    q = {"vn30_snapshots": 0, "market_snapshots": 0, "connect": 0, "stale": 0, "resubscribe_error": 0,
         "write_error": 0}
    vn30 = day_dir / "rest_snapshots.jsonl"
    if vn30.exists():
        with open(vn30, encoding="utf-8") as fh:
            q["vn30_snapshots"] = sum(1 for line in fh if '"rows"' in line)
    market = day_dir / "market_snapshots.jsonl.gz"
    if market.exists():
        try:
            with gzip.open(market, "rt", encoding="utf-8") as fh:
                q["market_snapshots"] = sum(1 for line in fh if '"rows"' in line)
        except (OSError, EOFError):  # file đang được ghi dở ở cuối
            pass
    events = day_dir / "stream.jsonl"
    names = {"connect": "connect", "stale": "stale", "resubscribe_error": "resubscribe_error",
             "market_write_error": "write_error"}
    if events.exists():
        with open(events, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                key = names.get(rec.get("event"))
                if key:
                    q[key] += 1
    return q

__all__ = ["available_days", "load", "snapshot_metrics", "exit_cost", "walk_book", "intraday",
           "status", "quality", "invariant_results"]
