"""Trạng thái sổ lệnh dựng từ luồng WebSocket của SSI, xuất ra dòng dữ liệu theo lược đồ chuẩn của dự án."""
from __future__ import annotations

import math
import re
from typing import Any

from src.data.parse import STOCK_FIELDS

LEVELS = (1, 2, 3)

# Trường giữ lại khi ghi toàn thị trường (~1.600 mã): sổ lệnh 3 mức + trần/sàn + giao dịch (giảm dung lượng).
KEEP_FIELDS = (["symbol", "exchangeCode", "marketCode"]
               + [f"{s}{k}{i}" for i in LEVELS for s in ("bid", "ask") for k in ("Price", "Vol")]
               + ["ceilingPrice", "floorPrice", "refPrice", "closePrice", "totalTradingVolume", "totalTradingValue"])
# VN30 (mỗi 5 giây): giữ thêm OHLC, khối lượng khớp gần nhất, khối ngoại (đủ cho Kyle's lambda, Roll...)
VN30_FIELDS = ["symbol", "exchangeCode", "marketCode"] + STOCK_FIELDS


def compact_row(r: dict, fields: list[str] = KEEP_FIELDS) -> dict:
    # Giữ cả giá trị null: với sổ lệnh, null nghĩa là mức giá đó TRỐNG (khác với "không gửi trường")
    return {k: r[k] for k in fields if k in r}
# Cổ phiếu: mã 3 ký tự (HPG, SHS...). Loại chứng quyền (CHPG2501), ETF (E1VFVN30), trái phiếu, phái sinh.
STOCK_SYMBOL = re.compile(r"^[A-Z][A-Z0-9]{2}$")
BOARDS = ("HOSE", "HNX", "UPCOM")


def is_stock_symbol(symbol: str) -> bool:
    return bool(STOCK_SYMBOL.match(symbol or ""))


def _num(x: Any) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def median(values: list[float]) -> float | None:
    v = sorted(values)
    if not v:
        return None
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


class PriceScaler:
    """Quy mọi giá về ĐỒNG. mode: 'auto' | '1' | '1000'."""

    def __init__(self, mode: str = "auto"):
        self.mode = mode
        self.master_factor = 1.0 if mode != "1000" else 1000.0
        self.feed_in_dong = False  # True khi đã thấy giá thô >= 5.000: cả luồng tính bằng đồng

    def calibrate_master(self, refs: list[float]) -> None:
        """Chế độ auto: nếu giá tham chiếu trung vị toàn thị trường < 500 thì hiểu là nghìn đồng."""
        if self.mode == "auto":
            m = median([r for r in refs if r and r > 0])
            self.master_factor = 1000.0 if (m is not None and m < 500) else 1.0

    def master(self, p: Any) -> float | None:
        v = _num(p)
        return None if v is None else v * self.master_factor

    def price(self, p: Any, hint: float | None) -> float | None:
        """Giá quote/trade về đồng. hint = giá tham chiếu (đồng) của chính mã đó nếu đã biết."""
        v = _num(p)
        if v is None or v <= 0:
            return None
        if self.mode == "1":
            return v
        if self.mode == "1000":
            return v * 1000.0
        if v >= 5000:
            self.feed_in_dong = True  # không cổ phiếu nào giá 5 triệu đồng -> luồng chắc chắn tính bằng đồng
        if hint and hint > 0:
            return v * 1000.0 if abs(v * 1000.0 - hint) < abs(v - hint) else v
        # Chưa có giá tham chiếu: cả luồng dùng CHUNG một đơn vị, nên khi đã biết là đồng thì 100 nghĩa là 100đ.
        # (17/11/2026: thiếu giá tham chiếu, giá 100đ của DKC, HHN bị hiểu nhầm thành 100.000đ.)
        if self.feed_in_dong:
            return v
        return v * 1000.0 if v < 200 else v


class BookState:
    """Giữ trạng thái mới nhất của từng mã từ các thông điệp stream; `rows()` xuất ảnh chụp."""

    def __init__(self, boards: dict[str, str], scale: str = "auto"):
        self.boards = dict(boards)  # mã -> HOSE/HNX/UPCOM
        self.scaler = PriceScaler(scale)
        self.state: dict[str, dict] = {s: {} for s in self.boards}
        self.msg_count = 0
        self.last_msg_ts: float | None = None
        self.unknown_symbols: set[str] = set()

    # ---- nạp dữ liệu tham chiếu (REST)
    def set_master(self, items: list[tuple[str, Any, Any, Any]]) -> None:
        """items: (mã, trần, sàn, tham chiếu) — giá trị thô từ get_master_data."""
        self.scaler.calibrate_master([_num(i[3]) or 0 for i in items])
        for sym, ceil, floor, ref in items:
            if sym not in self.state:
                continue
            st = self.state[sym]
            st["ceilingPrice"] = self.scaler.master(ceil)
            st["floorPrice"] = self.scaler.master(floor)
            st["refPrice"] = self.scaler.master(ref)

    # ---- thông điệp stream
    def apply(self, msg: Any, now_ts: float | None = None) -> bool:
        """Cập nhật trạng thái từ một thông điệp SDK (QuoteMessage/TradeMessage/ForeignRoomMessage)."""
        kind = type(msg).__name__
        sym = getattr(msg, "symbol", None)
        if kind not in ("QuoteMessage", "TradeMessage", "ForeignRoomMessage") or not sym:
            return False
        if sym not in self.state:
            self.unknown_symbols.add(sym)  # ngoài phạm vi (ví dụ chứng quyền): bỏ qua, không tạo dòng
            return False
        st = self.state[sym]
        hint = st.get("refPrice") or st.get("closePrice")
        if kind == "QuoteMessage":
            for side, prices, vols in (("bid", msg.bid_prices, msg.bid_volumes), ("ask", msg.ask_prices, msg.ask_volumes)):
                for i in LEVELS:
                    p = self.scaler.price(prices[i - 1], hint) if i <= len(prices) else None
                    v = _num(vols[i - 1]) if i <= len(vols) else None
                    st[f"{side}Price{i}"] = p
                    st[f"{side}Vol{i}"] = v if p is not None else None
        elif kind == "TradeMessage":
            st["closePrice"] = self.scaler.price(msg.price, hint)
            st["closeVol"] = _num(msg.quantity)
            st["totalTradingVolume"] = _num(msg.total_volume)
            for field, key in (("open", "openPrice"), ("high", "highPrice"), ("low", "lowPrice"), ("avg", "averagePrice")):
                val = getattr(msg, field, None)
                if val not in (None, 0, "0"):
                    st[key] = self.scaler.price(val, hint)
        else:  # ForeignRoomMessage
            st["foreignRoom"] = _num(msg.total_room)
            st["foreignRemain"] = _num(msg.current_room)
            st["foreignBuyVolume"] = _num(msg.buy_quantity)
            st["foreignSellVolume"] = _num(msg.sell_quantity)
            st["foreignBuyValue"] = _num(msg.buy_value)
            st["foreignSellValue"] = _num(msg.sell_value)
            if st["foreignBuyValue"] is not None and st["foreignSellValue"] is not None:
                st["foreignNetValue"] = st["foreignBuyValue"] - st["foreignSellValue"]
        self.msg_count += 1
        if now_ts is not None:
            self.last_msg_ts = now_ts
        return True

    # ---- ảnh chụp theo lược đồ chuẩn của dự án
    def rows(self, symbols: list[str] | None = None, only_with_book: bool = True) -> list[dict]:
        """Danh sách dòng ảnh chụp. only_with_book: bỏ mã chưa nhận được quote nào."""
        out = []
        for sym in symbols if symbols is not None else self.state:
            st = self.state.get(sym)
            if not st:
                continue
            if only_with_book and not any(k.startswith(("bidPrice", "askPrice")) for k in st):
                continue
            board = self.boards.get(sym, "HOSE")
            row = {"symbol": sym, "exchangeCode": board, "marketCode": board, "stockType": "ST"}
            row.update({k: v for k, v in st.items()})
            out.append(row)
        return out
