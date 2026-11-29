from datetime import datetime

from src.common import VN_TZ, next_session_window


def at(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=VN_TZ)


def test_thursday_evening_goes_to_friday_morning():
    start, end = next_session_window(at(2026, 11, 12, 20, 0))  # thứ Năm tối
    assert start == at(2026, 11, 13, 8, 50) and end == at(2026, 11, 13, 15, 5)


def test_friday_evening_skips_weekend():
    start, _ = next_session_window(at(2026, 11, 13, 16, 0))  # thứ Sáu sau phiên
    assert start == at(2026, 11, 16, 8, 50)  # thứ Hai


def test_during_session_records_rest_of_today():
    start, end = next_session_window(at(2026, 11, 13, 10, 30))
    assert start == at(2026, 11, 13, 8, 50) and end == at(2026, 11, 13, 15, 5)


def test_saturday_goes_to_monday():
    start, _ = next_session_window(at(2026, 11, 14, 9, 0))
    assert start.weekday() == 0 and start.day == 16
