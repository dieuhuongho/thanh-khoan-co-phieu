"""Ghi dữ liệu thô xuống đĩa: JSON Lines theo ngày và file nén nối tiếp."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from src.common import now_vn

log = logging.getLogger("ssi_storage")


class JsonlWriter:
    """Ghi từng dòng JSON, tự chuyển file khi sang ngày mới."""

    def __init__(self, base: Path, name: str):
        self.base, self.name = base, name
        self._day: str | None = None
        self._fh = None

    def write(self, record: dict) -> None:
        day = now_vn().strftime("%Y-%m-%d")
        if day != self._day:
            self.close()
            folder = self.base / day
            folder.mkdir(parents=True, exist_ok=True)
            self._fh = open(folder / self.name, "a", encoding="utf-8")
            self._day = day
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None


class GzipMemberWriter:
    """Mỗi bản ghi nối vào file .jsonl.gz như một 'gzip member' riêng (định dạng gzip chuẩn cho phép nối)."""

    def __init__(self, base: Path, name: str, latest_name: str):
        self.base, self.name, self.latest_name = base, name, latest_name

    def write(self, record: dict) -> None:
        import gzip

        folder = self.base / now_vn().strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with open(folder / self.name, "ab") as fh:
            fh.write(gzip.compress(line.encode("utf-8")))
        tmp = folder / (self.latest_name + ".tmp")
        tmp.write_text(line, encoding="utf-8")
        # Thay thế nguyên khối để dashboard không đọc phải file dở. Trên Windows việc thay file bị từ chối nếu ngay lúc đó
        # chương trình khác (dashboard, phần mềm diệt virus) đang mở nó -> thử lại vài lần; thất bại hẳn thì bỏ qua lần
        # cập nhật này (file .gz mới là bản ghi gốc), TUYỆT ĐỐI không để lỗi này làm dừng bộ ghi.
        for attempt in range(6):
            try:
                os.replace(tmp, folder / self.latest_name)
                return
            except PermissionError:
                time.sleep(0.05 * (attempt + 1))
        log.warning("Không cập nhật được %s (file đang bị mở); bỏ qua lần này", self.latest_name)
