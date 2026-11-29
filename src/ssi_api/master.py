"""Giá tham chiếu / trần / sàn của một ngày (SSI `masterdata`), lưu ở data_raw/<ngày>/master.json."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from src.common import ROOT

from .book import PriceScaler, is_stock_symbol
from .config import build_sdk_config, load_ssi_settings

log = logging.getLogger("ssi_master")


def _f(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and x > 0 else None


def to_mapping(items: list[tuple], mode: str = "auto") -> dict[str, dict[str, float]]:
    """items: (mã, trần, sàn, tham chiếu) thô từ SSI -> {mã: {ceilingPrice, floorPrice, refPrice}} tính bằng đồng."""
    scaler = PriceScaler(mode)
    scaler.calibrate_master([_f(i[3]) or 0.0 for i in items])
    out: dict[str, dict[str, float]] = {}
    for sym, ceil, floor, ref in items:
        r = _f(ref)
        if r is None:
            continue
        out[sym] = {"ceilingPrice": scaler.master(_f(ceil)), "floorPrice": scaler.master(_f(floor)),
                    "refPrice": scaler.master(r)}
    return out


def save_master(folder: Path, day: str, mapping: dict[str, dict[str, float]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "master.json.tmp"
    tmp.write_text(json.dumps({"day": day, "symbols": mapping}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(folder / "master.json")


async def backfill(day: str, mode: str) -> int:
    from ssi_sdk import AsyncAuth, AsyncData

    settings = load_ssi_settings()
    d = day.replace("-", "/")
    async with AsyncAuth(build_sdk_config(settings)) as auth:
        await auth.authenticate(otp=settings.otp or None)
        async with AsyncData(auth) as data:
            master = await data.market_data.get_master_data_historical(d, d)
    items = [(m.symbol, m.ceiling, m.floor, m.ref_price) for m in master if is_stock_symbol(m.symbol)]
    mapping = to_mapping(items, mode)
    if mapping:
        save_master(settings.data_dir / day, day, mapping)
    return len(mapping)


def main() -> None:
    ap = argparse.ArgumentParser(description="Lấy giá tham chiếu/trần/sàn của một ngày và lưu master.json")
    ap.add_argument("--day", required=True, help="YYYY-MM-DD")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    n = asyncio.run(backfill(args.day, load_ssi_settings().quote_scale))
    print(f"{args.day}: lưu giá tham chiếu cho {n} mã" if n else f"{args.day}: SSI chưa trả giá tham chiếu cho ngày này")


if __name__ == "__main__":
    main()
