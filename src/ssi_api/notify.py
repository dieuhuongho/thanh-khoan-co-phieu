"""Thông báo Windows (góc màn hình) khi bộ ghi gặp sự cố, để không phải ngồi canh."""
from __future__ import annotations

import logging
import os
import subprocess
import sys

log = logging.getLogger("ssi_notify")

# AppID của PowerShell: Windows 10/11 hiển thị toast mà không cần đăng ký ứng dụng riêng
_PS_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
_TOAST_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
    "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$x = $t.GetElementsByTagName('text');"
    "$x.Item(0).AppendChild($t.CreateTextNode($env:NA01_TITLE)) > $null;"
    "$x.Item(1).AppendChild($t.CreateTextNode($env:NA01_BODY)) > $null;"
    "$n = [Windows.UI.Notifications.ToastNotification]::new($t);"
    f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{_PS_APP_ID}').Show($n)"
)


class Notifier:
    def send(self, title: str, body: str) -> None:
        """Ghi log và hiện thông báo Windows. Lỗi gửi chỉ ghi log, không bao giờ làm dừng bộ ghi."""
        log.warning("CẢNH BÁO | %s | %s", title, body)
        if sys.platform != "win32":
            return
        try:
            # Truyền nội dung qua biến môi trường, không ghép vào câu lệnh -> không lo ký tự đặc biệt
            env = {**os.environ, "NA01_TITLE": title[:120], "NA01_BODY": body[:250]}
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST_PS],
                           env=env, timeout=15, capture_output=True, check=False)
        except (OSError, subprocess.SubprocessError) as e:
            log.error("Không hiện được thông báo Windows: %s", e)


if __name__ == "__main__":
    Notifier().send("Thử thông báo", "Nếu bạn thấy tin này thì cảnh báo của bộ ghi đã hoạt động.")
    print("Đã gửi thông báo Windows.")
