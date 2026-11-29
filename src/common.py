"""Tiện ích dùng chung: thư mục gốc, múi giờ Việt Nam, giờ giao dịch và lịch phiên."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parents[1]

SESSION_START = (8, 50)  # bắt đầu ghi trước ATO 9:00
SESSION_END = (15, 5)    # sau ATC 14:45 và phiên thỏa thuận


def now_vn() -> datetime:
    return datetime.now(VN_TZ)


def in_trading_hours(t: datetime) -> bool:
    """Giờ khớp lệnh HOSE (thứ 2–6): 9:00–11:30 và 13:00–14:45."""
    if t.weekday() >= 5:
        return False
    hm = (t.hour, t.minute)
    return (9, 0) <= hm < (11, 30) or (13, 0) <= hm < (14, 45)


def parse_until(text: str) -> datetime:
    """'15:05' -> thời điểm 15:05 kế tiếp theo giờ Việt Nam (hôm nay nếu chưa qua, ngược lại ngày mai)."""
    h, m = map(int, text.split(":"))
    t = now_vn().replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > now_vn() else t + timedelta(days=1)


def next_session_window(now: datetime) -> tuple[datetime, datetime]:
    """Khung ghi của phiên giao dịch kế tiếp (thứ 2–6) chưa kết thúc tính từ `now`."""
    day = now
    while True:
        start = day.replace(hour=SESSION_START[0], minute=SESSION_START[1], second=0, microsecond=0)
        end = day.replace(hour=SESSION_END[0], minute=SESSION_END[1], second=0, microsecond=0)
        if day.weekday() < 5 and now < end:
            return start, end
        day = (day + timedelta(days=1)).replace(hour=0, minute=0)
