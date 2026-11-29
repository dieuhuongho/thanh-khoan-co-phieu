from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from src.common import ROOT


@dataclass(frozen=True)
class SsiSettings:
    client_id: str
    api_key: str
    api_secret: str
    private_key: str
    otp: str
    data_dir: Path
    quote_scale: str  # "auto" | "1" | "1000": đơn vị giá của topic quote (xem src/ssi_api/book.py)

    def __repr__(self) -> str:
        return f"SsiSettings(client_id={self.client_id[:3]}***, api_key={self.api_key[:4]}***)"


def load_ssi_settings() -> SsiSettings:
    load_dotenv(ROOT / ".env")
    missing = [k for k in ("SSI_API_KEY", "SSI_API_SECRET") if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            f"Thiếu {missing} trong file .env. Tạo API Key ở https://developers.ssi.com.vn "
            "(Bảng điều khiển -> Quản lý API Key), rồi điền SSI_API_KEY và SSI_API_SECRET vào .env."
        )
    key_file = os.getenv("SSI_PRIVATE_KEY_FILE", "").strip()
    private_key = Path(key_file).read_text(encoding="utf-8") if key_file else os.getenv("SSI_PRIVATE_KEY", "")
    data_dir = Path(os.getenv("DATA_DIR", "data_raw"))
    if not data_dir.is_absolute():
        data_dir = ROOT / data_dir
    return SsiSettings(
        client_id=os.getenv("SSI_CLIENT_ID", ""),
        api_key=os.environ["SSI_API_KEY"],
        api_secret=os.environ["SSI_API_SECRET"],
        private_key=private_key,
        otp=os.getenv("SSI_OTP", "").strip(),
        data_dir=data_dir,
        quote_scale=os.getenv("SSI_QUOTE_PRICE_SCALE", "auto").strip().lower() or "auto",
    )


def build_sdk_config(s: SsiSettings):
    """Tạo ssi_sdk.Config (import trễ để các module khác không bắt buộc cài ssi-sdk)."""
    from ssi_sdk import Config

    kwargs = dict(client_id=s.client_id, api_key=s.api_key, api_secret=s.api_secret, log_level="WARNING")
    if s.private_key:
        kwargs["private_key"] = s.private_key
    return Config(**kwargs)
