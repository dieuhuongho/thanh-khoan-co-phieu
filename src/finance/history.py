"""Chỉ số thanh khoản ƯỚC TÍNH từ nến 1 phút + tổng hợp ngày (không có sổ lệnh)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

_K = 3 - 2 * math.sqrt(2)
MIN_BARS = 60  # dưới ~60 nến 1 phút trong ngày (~1/4 phiên) thì không ước tính spread/Amihud/biến động
# Spread Corwin–Schultz tính trên nến GỘP 15 phút: nến 1 phút quá phẳng (giá nhảy theo bước giá) nên chỉ ước tính
# được ~20% số mã; 15 phút cho ~55% và sát spread thật hơn (kiểm trên 13/11: HPG 21,9 bps so với 23,7 bps từ sổ lệnh,
# VCB 17,5 so với 18,6). Amihud và biến động vẫn tính trên nến 1 phút.
CS_MINUTES = 15


def corwin_schultz(high: np.ndarray, low: np.ndarray, clip: bool = True) -> np.ndarray:
    """Spread tương đối ước tính cho từng cặp nến liên tiếp (độ dài n-1); NaN nếu dữ liệu không hợp lệ."""
    h, l = np.asarray(high, float), np.asarray(low, float)
    if len(h) < 2:
        return np.array([])
    ok = (h > 0) & (l > 0) & (h >= l)
    hl = np.where(ok, np.log(np.where(ok, h, 1) / np.where(ok, l, 1)), np.nan)
    beta = hl[:-1] ** 2 + hl[1:] ** 2
    hh = np.maximum(h[:-1], h[1:])
    ll = np.minimum(l[:-1], l[1:])
    with np.errstate(invalid="ignore", divide="ignore"):
        gamma = np.log(hh / ll) ** 2
        alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / _K - np.sqrt(gamma / _K)
        s = 2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))
    s = np.where(np.isfinite(s), s, np.nan)
    return np.maximum(s, 0.0) if clip else s


def aggregate_bars(df: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Gộp nến 1 phút thành nến `minutes` phút (cao nhất / thấp nhất theo từng khung)."""
    if df.empty:
        return pd.DataFrame(columns=["h", "l"])
    key = pd.to_datetime("2000-01-01 " + df["t"].astype(str), errors="coerce").dt.floor(f"{minutes}min")
    return df.assign(k=key).dropna(subset=["k"]).groupby("k").agg(h=("h", "max"), l=("l", "min"))


def bars_frame(m1: list[list]) -> pd.DataFrame:
    return pd.DataFrame(m1, columns=["t", "o", "h", "l", "c", "v", "val"]) if m1 else pd.DataFrame(
        columns=["t", "o", "h", "l", "c", "v", "val"])


def symbol_metrics(m1: list[list], daily: dict | None) -> dict:
    """Chỉ số một mã trong một ngày từ nến 1 phút + tổng hợp ngày."""
    df = bars_frame(m1)
    out: dict = {"bars": len(df), "cs_bps": np.nan, "amihud": np.nan, "vol_bps": np.nan, "value": np.nan,
                 "close": np.nan, "ret_pct": np.nan}
    if len(df) >= MIN_BARS:  # quá ít nến (mã ít giao dịch): ước tính vô nghĩa, để trống thay vì ra số 0 gây hiểu nhầm
        coarse = aggregate_bars(df, CS_MINUTES)
        s = corwin_schultz(coarse["h"].to_numpy(), coarse["l"].to_numpy(), clip=False) if len(coarse) >= 12 \
            else np.array([])
        if np.isfinite(s).any():
            mean_s = float(np.nanmean(s))
            # Trung bình <= 0 nghĩa là nhiễu lấn át tín hiệu: KHÔNG ước tính được (NaN), không phải "spread bằng 0"
            out["cs_bps"] = mean_s * 1e4 if mean_s > 0 else np.nan
        ret = np.log(df["c"].astype(float).where(df["c"] > 0)).diff()
        out["vol_bps"] = float(ret.std() * 1e4) if ret.notna().sum() > 2 else np.nan
        val = df["val"].astype(float).replace(0, np.nan)
        am = (ret.abs() / val).replace([np.inf, -np.inf], np.nan)
        out["amihud"] = float(am.mean() * 1e9) if am.notna().any() else np.nan
    if len(df) >= 1:
        out["value"] = float(df["val"].sum())
        out["close"] = float(df["c"].iloc[-1])
    if daily:
        out["ret_pct"] = daily.get("price_change_percent")
        if daily.get("close_price"):
            out["close"] = out["close"] if np.isfinite(out["close"]) else float(daily["close_price"])
        fb, fs = daily.get("total_foreign_buy_value"), daily.get("total_foreign_sell_value")
        out["foreign_net"] = (fb - fs) if fb is not None and fs is not None else np.nan
        tot, rem = daily.get("total_foreign_room"), daily.get("remain_foreign_room")
        out["room_used_pct"] = (1 - rem / tot) * 100 if tot and rem is not None and tot > 0 else np.nan
        if not np.isfinite(out["value"]) and daily.get("total_match_value"):
            out["value"] = float(daily["total_match_value"])
    return out
