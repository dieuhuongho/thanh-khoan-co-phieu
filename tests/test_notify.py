from datetime import datetime

from src.common import VN_TZ, in_trading_hours
from src.ssi_api import notify


def at(d, h, m):
    return datetime(2026, 11, d, h, m, tzinfo=VN_TZ)


def test_trading_hours():
    assert in_trading_hours(at(13, 9, 0))        # thứ Sáu 9:00
    assert not in_trading_hours(at(13, 8, 59))
    assert not in_trading_hours(at(13, 12, 0))   # nghỉ trưa
    assert in_trading_hours(at(13, 14, 44))
    assert not in_trading_hours(at(14, 10, 0))   # thứ Bảy


def test_send_shows_windows_toast_and_never_raises(monkeypatch):
    sent = {}

    def fake_run(*a, **k):
        sent["toast"] = k["env"]["NA01_TITLE"]
        raise notify.subprocess.SubprocessError("lỗi giả lập")  # lỗi gửi không được làm dừng bộ ghi

    monkeypatch.setattr(notify.subprocess, "run", fake_run)
    monkeypatch.setattr(notify.sys, "platform", "win32")
    notify.Notifier().send("Tiêu đề", "Nội dung")  # không được văng lỗi
    assert sent["toast"] == "Tiêu đề"


def test_send_only_logs_on_other_platforms(monkeypatch):
    called = []
    monkeypatch.setattr(notify.subprocess, "run", lambda *a, **k: called.append(1))
    monkeypatch.setattr(notify.sys, "platform", "linux")
    notify.Notifier().send("a", "b")
    assert not called
