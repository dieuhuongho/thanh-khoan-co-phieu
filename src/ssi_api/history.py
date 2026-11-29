"""Lấy LỊCH SỬ từ SSI FastConnect: nến 1 phút (mở/cao/thấp/đóng/khối lượng/giá trị) và tổng hợp theo ngày (gồm khối ngoại mua/bán, room)."""
from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from src.common import ROOT, VN_TZ

from .book import PriceScaler, is_stock_symbol
from .config import build_sdk_config, load_ssi_settings

log = logging.getLogger("ssi_history")
PROVIDER = "SSI FastConnect"
CONCURRENCY = 4  # SDK tự giới hạn 10 request/giây; giữ thấp để không tranh chỗ với bộ ghi đang chạy


def _day_key(trading_date: str) -> str:
    """'2026/11/13 09:15:00' hoặc '2026-11-13T09:15' -> '2026-11-13'."""
    return str(trading_date)[:10].replace("/", "-")


def _time_of(trading_date: str) -> str:
    s = str(trading_date).replace("T", " ")
    return s[11:19] if len(s) >= 19 else s[11:]


def split_bars(bars: list, factor_hint: dict | None = None) -> dict[str, list[list]]:
    """Gom danh sách OHLCData theo ngày -> {'2026-11-13': [[giờ, o, h, l, c, KL, giá trị], ...]} (theo giờ tăng dần)."""
    out: dict[str, list[list]] = defaultdict(list)
    for b in bars:
        out[_day_key(b.trading_date)].append([_time_of(b.trading_date), b.open_price, b.high_price, b.low_price,
                                              b.close_price, b.volume, b.value])
    for rows in out.values():
        rows.sort(key=lambda r: r[0])
    return out


def pick_factor(m1_rows: list[list], ref_hint: float | None, mode: str = "auto") -> float:
    """Hệ số đưa giá nến về ĐỒNG (nến có thể ở nghìn đồng). Dùng giá tham chiếu của ngày làm mốc."""
    if mode == "1":
        return 1.0
    if mode == "1000":
        return 1000.0
    closes = sorted(r[4] for r in m1_rows if r[4] and r[4] > 0)
    if not closes:
        return 1.0
    c = closes[len(closes) // 2]
    scaled = PriceScaler("auto").price(c, ref_hint)
    return 1000.0 if scaled is not None and scaled > c * 500 else 1.0  # chỉ có 2 khả năng: đồng hoặc nghìn đồng


def summary_to_dict(s) -> dict:
    return {k: getattr(s, k, None) for k in (
        "trading_date", "price_change", "price_change_percent", "open_price", "high_price", "low_price",
        "close_price", "average_price", "total_match", "total_match_value", "total_foreign_buy",
        "total_foreign_buy_value", "total_foreign_sell", "total_foreign_sell_value", "remain_foreign_room",
        "total_foreign_room", "total_deal", "total_deal_value", "ceiling", "floor", "ref_price")}


def weekdays(start: date, end: date) -> list[date]:
    d, out = start, []
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


async def fetch_symbol(data, sym: str, start: date, end: date, sem: asyncio.Semaphore, scale: str) -> tuple[str, dict]:
    """Nến 1 phút (đọc hết các trang) + tổng hợp ngày của một mã trong khoảng ngày; trả {ngày: {...}}."""
    f, t = start.strftime("%Y/%m/%d"), end.strftime("%Y/%m/%d")
    async with sem:
        bars, page = [], 1
        while True:
            chunk = await data.market_data.get_ohlc_1minute_historical(sym, f, t, page=page, size=1000)
            bars.extend(chunk)
            if len(chunk) < 1000 or page >= 30:
                break
            page += 1
        summaries = await data.market_data.get_securities_summary_historical(sym, f, t)
    by_day_bars = split_bars(bars)
    by_day_sum = {_day_key(s.trading_date): summary_to_dict(s) for s in summaries}
    out = {}
    for d in set(by_day_bars) | set(by_day_sum):
        daily = by_day_sum.get(d)
        ref = (daily or {}).get("ref_price") or None
        rows = by_day_bars.get(d, [])
        k = pick_factor(rows, ref, scale)
        if k != 1.0:
            rows = [[r[0]] + [x * k for x in r[1:5]] + [r[5], r[6]] for r in rows]
        out[d] = {"m1": rows, "daily": daily, "price_factor": k}
    return sym, out


async def run(start: date, end: date, universe: str, out_dir: Path) -> None:
    from ssi_sdk import AsyncAuth, AsyncData, AuthenticationError
    from ssi_sdk.enums.market_data import Board

    s = load_ssi_settings()
    async with AsyncAuth(build_sdk_config(s)) as auth:
        try:
            await auth.authenticate(otp=s.otp or None)
        except AuthenticationError as e:
            raise RuntimeError(f"SSI từ chối xác thực: {e}") from e
        async with AsyncData(auth) as data:
            boards: dict[str, str] = {}
            for b in (Board.HOSE, Board.HNX, Board.UPCOM):
                for it in await data.market_data.get_securities_info_by_board(b):
                    if is_stock_symbol(it.symbol):
                        boards[it.symbol] = b.value
            vn30 = sorted(i.symbol for i in await data.market_data.get_securities_info_by_index("VN30"))
            symbols = vn30 if universe == "vn30" else sorted(boards)
            log.info("Lấy lịch sử %s → %s cho %d mã (%s)", start, end, len(symbols), universe)
            sem = asyncio.Semaphore(CONCURRENCY)
            per_day: dict[str, dict] = defaultdict(dict)
            done = 0
            tasks = [asyncio.create_task(fetch_symbol(data, x, start, end, sem, s.quote_scale)) for x in symbols]
            for fut in asyncio.as_completed(tasks):
                try:
                    sym, days = await fut
                except Exception as e:  # noqa: BLE001 - một mã lỗi không làm hỏng cả đợt
                    log.warning("Bỏ qua một mã do lỗi: %s", e)
                    continue
                for d, payload in days.items():
                    per_day[d][sym] = {**payload, "board": boards.get(sym, "HOSE")}
                done += 1
                if done % 100 == 0:
                    log.info("Đã xong %d/%d mã", done, len(symbols))
    wanted = {d.strftime("%Y-%m-%d") for d in weekdays(start, end)}
    for d, syms in sorted(per_day.items()):
        if d not in wanted:
            continue
        folder = out_dir / d
        folder.mkdir(parents=True, exist_ok=True)
        payload = {"provider": PROVIDER, "saved_at": datetime.now(VN_TZ).isoformat(), "date": d, "vn30": vn30,
                   "universe": universe, "symbols": syms}
        with gzip.open(folder / "ssi_history.json.gz", "wt", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        n_bars = sum(len(v["m1"]) for v in syms.values())
        log.info("%s: %d mã, %s nến 1 phút -> %s", d, len(syms), f"{n_bars:,}", folder / "ssi_history.json.gz")
    missing = sorted(wanted - set(per_day))
    if missing:
        log.warning("Không có dữ liệu cho các ngày: %s (ngày lễ, hoặc ngoài phạm vi 1 năm của SSI)", ", ".join(missing))


def main() -> None:
    ap = argparse.ArgumentParser(description="Lấy lịch sử nến 1 phút + tổng hợp ngày từ SSI")
    ap.add_argument("--from", dest="start", required=True, help="YYYY-MM-DD")
    ap.add_argument("--to", dest="end", default=None, help="YYYY-MM-DD (mặc định = --from)")
    ap.add_argument("--universe", choices=["all", "vn30"], default="all")
    args = ap.parse_args()
    (ROOT / "logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler()])
    logging.getLogger("httpx").setLevel(logging.WARNING)  # mỗi request một dòng: quá ồn khi lấy cả thị trường
    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end or args.start)
    if end < start:
        raise SystemExit("--to phải >= --from")
    try:
        asyncio.run(run(start, end, args.universe, load_ssi_settings().data_dir))
    except RuntimeError as e:
        print(f"LỖI: {e}")


if __name__ == "__main__":
    main()
