"""Các thước đo thanh khoản từ sổ lệnh 3 mức giá."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

LEVELS = (1, 2, 3)


def tick_size_hose(price: float) -> float:
    """Bước giá cổ phiếu HOSE: <10.000đ: 10đ; 10.000–<50.000đ: 50đ; >=50.000đ: 100đ."""
    if price < 10_000:
        return 10.0
    if price < 50_000:
        return 50.0
    return 100.0


@dataclass(frozen=True)
class Fill:
    vwap: float          # giá khớp bình quân
    cost_bps: float      # chi phí so với giá giữa, điểm cơ bản (1 bps = 0,01%)
    filled_value: float  # giá trị khớp được trong 3 mức (VND)
    fully_filled: bool   # 3 mức có đủ chỗ cho cả lệnh không


def simulate_market_order(levels: list[tuple[float, float]], notional: float, mid: float) -> Fill:
    """Khớp một lệnh thị trường giá trị `notional` VND lần lượt qua các mức giá (tốt nhất trước)."""
    if notional <= 0 or not (mid > 0):
        raise ValueError("notional và mid phải dương")
    remaining, cost, shares = notional, 0.0, 0.0
    full = False  # True khi phần còn lại không đủ mua thêm 1 cổ phiếu ở mức đang xét
    for price, vol in levels:
        if not (price > 0 and vol > 0):
            continue
        affordable = math.floor(remaining / price)
        if affordable == 0:
            full = True
            break
        take = min(vol, affordable)
        cost += take * price
        shares += take
        remaining -= take * price
        if take < vol:  # mức này còn hàng, nghĩa là tiền đã hết
            full = True
            break
    if shares == 0:
        return Fill(math.nan, math.nan, 0.0, False)
    if not full:  # đã ăn hết 3 mức: chỉ coi là đủ nếu tiền còn lại không mua nổi 1 cổ phiếu
        last_price = max(p for p, v in levels if p > 0 and v > 0)
        full = remaining < last_price
    vwap = cost / shares
    return Fill(vwap, abs(vwap - mid) / mid * 1e4, cost, full)


def add_book_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Thêm các cột chỉ số cho bảng sổ lệnh (đầu ra của src.data.parse.build_book)."""
    out = df.copy()
    two_sided = out["bidPrice1"].gt(0) & out["askPrice1"].gt(0)
    out["mid"] = np.where(two_sided, (out["bidPrice1"] + out["askPrice1"]) / 2, np.nan)
    out["spread"] = np.where(two_sided, out["askPrice1"] - out["bidPrice1"], np.nan)
    out["spread_bps"] = out["spread"] / out["mid"] * 1e4
    from .market import tick_count, tick_size  # bước giá theo sàn: HNX/UPCOM 100đ, HOSE theo bậc giá
    exch = out["exchange"] if "exchange" in out else pd.Series("HOSE", index=out.index)
    out["tick"] = [tick_size(p, e) if p > 0 else np.nan for p, e in zip(out["mid"], exch)]
    # giá mua và giá bán có thể nằm ở hai bậc giá HOSE khác nhau -> đếm bước riêng từng bậc.
    # Sổ lệnh chéo (bid >= ask) cho số âm/0 để phép soát bất biến vẫn bắt được, không bị che thành 0.
    out["spread_ticks"] = [
        np.nan if not two else (tick_count(b, a, e) if a >= b else -tick_count(a, b, e))
        for two, b, a, e in zip(two_sided, out["bidPrice1"], out["askPrice1"], exch)]
    out["depth_bid_vnd"] = sum(out[f"bidPrice{i}"].fillna(0) * out[f"bidVol{i}"].fillna(0) for i in LEVELS)
    out["depth_ask_vnd"] = sum(out[f"askPrice{i}"].fillna(0) * out[f"askVol{i}"].fillna(0) for i in LEVELS)
    tot = out["depth_bid_vnd"] + out["depth_ask_vnd"]
    out["imbalance"] = np.where(tot > 0, (out["depth_bid_vnd"] - out["depth_ask_vnd"]) / tot, np.nan)
    return out


def book_levels(row: pd.Series, side: str) -> list[tuple[float, float]]:
    """side='ask' cho lệnh mua (ăn bên bán), 'bid' cho lệnh bán."""
    return [(row[f"{side}Price{i}"], row[f"{side}Vol{i}"]) for i in LEVELS]


def add_slippage(df: pd.DataFrame, notional: float, side: str = "sell") -> pd.DataFrame:
    """Chi phí trượt giá khi mua/bán ngay `notional` VND tại từng thời điểm."""
    book_side = "bid" if side == "sell" else "ask"
    fills = [
        simulate_market_order(book_levels(r, book_side), notional, r["mid"]) if r["mid"] > 0 else Fill(np.nan, np.nan, 0, False)
        for _, r in df.iterrows()
    ]
    out = df.copy()
    tag = f"{side}_{int(notional / 1e6)}tr"
    out[f"cost_bps_{tag}"] = [f.cost_bps for f in fills]
    out[f"full_{tag}"] = [f.fully_filled for f in fills]
    return out


def robust_z(x: pd.Series, ref: pd.Series) -> pd.Series:
    """z = (x - trung vị) / (1,4826 * MAD) theo phân phối tham chiếu `ref` (vững với giá trị ngoại lai)."""
    med = ref.median()
    mad = (ref - med).abs().median()
    if not mad or np.isnan(mad):
        return pd.Series(np.nan, index=x.index)
    return (x - med) / (1.4826 * mad)
