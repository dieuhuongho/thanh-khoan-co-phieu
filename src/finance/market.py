"""Quy tắc thị trường theo từng sàn (HOSE, HNX, UPCOM)."""
from __future__ import annotations

from datetime import time

EXCHANGES = ("HOSE", "HNX", "UPCOM")
STOCK_TYPES = {"ST", ""}  # một số dòng có thể để trống loại; vẫn lọc thêm bằng sàn


def normalize_exchange(row: dict) -> str | None:
    """Lấy sàn từ exchangeCode/marketCode; trả None nếu không phải HOSE/HNX/UPCOM."""
    for key in ("exchangeCode", "marketCode"):
        v = str(row.get(key) or "").upper().strip()
        if v in ("HOSE", "HSX"):
            return "HOSE"
        if v in ("HNX",):
            return "HNX"
        if v in ("UPCOM", "UPC"):
            return "UPCOM"
    return None


def is_stock(row: dict) -> bool:
    """Cổ phiếu niêm yết/đăng ký giao dịch trên 3 sàn (không phải CW, ETF, trái phiếu, quỹ)."""
    if not row.get("symbol"):
        return False
    stype = str(row.get("stockType") or "").upper().strip()
    return stype in STOCK_TYPES and normalize_exchange(row) is not None


def tick_size(price: float, exchange: str | None = "HOSE") -> float:
    if exchange in ("HNX", "UPCOM"):
        return 100.0
    if price < 10_000:
        return 10.0
    if price < 50_000:
        return 50.0
    return 100.0


def tick_count(low: float, high: float, exchange: str | None = "HOSE") -> float:
    """Số bước giá từ `low` lên `high`, đếm riêng trong từng bậc giá."""
    if exchange in ("HNX", "UPCOM"):
        return (high - low) / 100.0
    edges = [0.0, 10_000.0, 50_000.0, float("inf")]
    return sum(max(0.0, min(high, b) - max(low, a)) / t for a, b, t in zip(edges, edges[1:], (10.0, 50.0, 100.0)))


def session_from_clock(t: time, exchange: str | None = "HOSE") -> str:
    if t < time(9, 0):
        return "PRE"
    if t < time(11, 30):
        if exchange in (None, "HOSE") and t < time(9, 15):
            return "ATO"
        return "LO"
    if t < time(13, 0):
        return "BREAK"
    if exchange == "UPCOM":
        return "LO" if t < time(15, 0) else "C"
    if t < time(14, 30):
        return "LO"
    if t < time(14, 45):
        return "ATC"
    if t < time(15, 0):
        return "PT"
    return "C"
