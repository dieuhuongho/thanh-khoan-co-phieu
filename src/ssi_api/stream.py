"""Bộ ghi sổ lệnh từ SSI FastConnect (WebSocket)."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from datetime import datetime

from src.common import ROOT, in_trading_hours, next_session_window, now_vn, parse_until

from .book import BOARDS, KEEP_FIELDS, VN30_FIELDS, BookState, compact_row, is_stock_symbol
from .config import SsiSettings, build_sdk_config, load_ssi_settings
from .master import save_master
from .master import to_mapping as to_master_mapping
from .notify import Notifier
from .storage import GzipMemberWriter, JsonlWriter

log = logging.getLogger("ssi_stream")
PROVIDER = "SSI FastConnect"
SUBSCRIBE_CHUNK = 50


class SsiRecorder:
    def __init__(self, settings: SsiSettings, stop_at: datetime, vn30_every: float = 5.0, market_every: float = 60.0,
                 otp: str | None = None, universe: str = "all"):
        self.s = settings
        self.stop_at = stop_at
        self.vn30_every = max(1.0, vn30_every)
        self.market_every = max(10.0, market_every)
        self.otp = otp or settings.otp or None
        self.universe = universe
        self.notifier = Notifier()
        self.rest_out = JsonlWriter(settings.data_dir, "rest_snapshots.jsonl")
        self.market_out = GzipMemberWriter(settings.data_dir, "market_snapshots.jsonl.gz", "latest_market.json")
        self.events = JsonlWriter(settings.data_dir, "stream.jsonl")
        self.book: BookState | None = None
        self.vn30: list[str] = []
        self.vn30_snaps = 0
        self.market_snaps = 0
        self._announced = False
        self._last_alert = -1e9
        self.stream = None
        self.auth = None

    def event(self, kind: str, **info) -> None:
        self.events.write({"recv_ts": now_vn().isoformat(), "event": kind, "provider": PROVIDER, **info})

    # ---------- xác thực + danh sách mã
    async def authenticate(self, auth) -> None:
        from ssi_sdk import AuthenticationError

        try:
            await auth.authenticate(otp=self.otp)
        except AuthenticationError as e:
            raise RuntimeError(
                f"SSI từ chối xác thực: {e}. Kiểm tra SSI_API_KEY/SSI_API_SECRET trong .env; nếu kênh stream cần OTP "
                "thì thêm --otp <mã> (hoặc SSI_OTP trong .env). OTP chỉ dùng được một lần, ngắn hạn.") from e
        log.info("Đăng nhập SSI FastConnect thành công")

    async def load_universe(self, data) -> None:
        from ssi_sdk.enums.market_data import Board

        boards: dict[str, str] = {}
        for b in (Board.HOSE, Board.HNX, Board.UPCOM):
            for it in await data.market_data.get_securities_info_by_board(b):
                if is_stock_symbol(it.symbol):
                    boards[it.symbol] = str(getattr(it.board, "value", it.board) or b.value).upper()
        vn30 = [it.symbol for it in await data.market_data.get_securities_info_by_index("VN30")]
        self.vn30 = sorted(s for s in vn30 if s in boards) or sorted(s for s in vn30 if is_stock_symbol(s))
        if self.universe == "vn30":
            boards = {s: boards.get(s, "HOSE") for s in self.vn30}
        for s in self.vn30:
            boards.setdefault(s, "HOSE")
        self.book = BookState({s: (b if b in BOARDS else "HOSE") for s, b in boards.items()}, self.s.quote_scale)
        await self.refresh_master(data)
        log.info("Phạm vi: %d cổ phiếu (VN30: %d), giá tham chiếu cho %d mã, hệ số giá master x%g",
                 len(self.book.state), len(self.vn30), self.master_count(), self.book.scaler.master_factor)
        folder = self.s.data_dir / now_vn().strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "vn30.json").write_text(json.dumps(self.vn30), encoding="utf-8")

    def master_count(self) -> int:
        return sum(1 for v in self.book.state.values() if v.get("refPrice"))

    async def refresh_master(self, data) -> int:
        """Lấy giá tham chiếu/trần/sàn của hôm nay."""
        master = await data.market_data.get_master_data()
        items = [(m.symbol, m.ceiling, m.floor, m.ref_price) for m in master]
        mapping = to_master_mapping(items, self.s.quote_scale)
        if not mapping:
            return 0
        self.book.set_master(items)
        save_master(self.s.data_dir / now_vn().strftime("%Y-%m-%d"), now_vn().strftime("%Y-%m-%d"),
                    {s: mapping[s] for s in mapping if s in self.book.state})
        return self.master_count()

    async def master_loop(self) -> None:
        """Nếu lúc khởi động chưa có (đủ) giá tham chiếu thì thử lại mỗi 60 giây cho tới khi phủ >= 90% số mã."""
        from ssi_sdk import AsyncData

        while now_vn() < self.stop_at and self.master_count() < 0.9 * len(self.book.state):
            await asyncio.sleep(60)
            try:
                async with AsyncData(self.auth) as data:
                    n = await self.refresh_master(data)
                if n:
                    log.info("Đã lấy được giá tham chiếu cho %d mã (thử lại sau khi khởi động)", n)
                    self.event("master_loaded", symbols=n)
            except Exception as e:  # noqa: BLE001 - thử lại sau 60 giây, không được làm dừng bộ ghi
                log.warning("Chưa lấy được giá tham chiếu: %s", e)

    # ---------- stream
    def _on_data(self, msg) -> None:
        assert self.book is not None
        self.book.apply(msg, time.monotonic())

    async def subscribe_all(self) -> None:
        assert self.book is not None and self.stream is not None
        syms = sorted(self.book.state)
        sv = self.stream.streaming
        if os.environ.get("SSI_SUBSCRIBE_MODE", "board") == "board":
            # Đăng ký theo CẢ SÀN (quote.HOSE@*...): 1 chủ đề nhận tin mọi mã trên sàn. Ngày 27/11 SSI từ chối
            # hầu hết đăng ký theo danh sách mã (chỉ nhận lô đầu), nên đây là cách mặc định. Tin của chứng quyền/ETF
            # trên sàn cũng tới, BookState tự bỏ qua mã không nằm trong danh sách cổ phiếu.
            from ssi_sdk.enums.market_data import Board

            boards = [Board.HOSE, Board.HNX, Board.UPCOM] if self.universe != "vn30" else [Board.HOSE]
            await sv.subscribe_board(boards)
            log.info("Đã đăng ký theo sàn %s cho %d mã", ", ".join(b.value for b in boards), len(syms))
            return
        pause = float(os.environ.get("SSI_SUBSCRIBE_PAUSE", "0.15"))  # giây giữa các yêu cầu đăng ký
        size = int(os.environ.get("SSI_SUBSCRIBE_CHUNK", SUBSCRIBE_CHUNK))  # số mã mỗi yêu cầu
        # Theo loại tin, sổ lệnh (quote) TRƯỚC: ngày 27/11 SSI chỉ nhận 2 yêu cầu đầu mỗi kết nối và từ chối phần
        # còn lại, nên gom cả danh sách vào 1 yêu cầu/loại (SSI_SUBSCRIBE_CHUNK=2000) để sổ lệnh luôn đủ mã.
        for sub in (sv.subscribe_symbol_quote, sv.subscribe_symbol_trade, sv.subscribe_symbol_room):
            for i in range(0, len(syms), size):
                await sub(syms[i:i + size])
                await asyncio.sleep(pause)
        log.info("Đã đăng ký quote/trade/room cho %d mã", len(syms))

    # ---------- vòng ghi
    async def vn30_loop(self) -> None:
        loop = asyncio.get_running_loop()
        next_at = loop.time() + 2
        while now_vn() < self.stop_at:
            await asyncio.sleep(max(0.0, next_at - loop.time()))
            next_at += self.vn30_every
            rows = [compact_row(r, VN30_FIELDS) for r in self.book.rows(self.vn30)]
            if not rows:
                continue
            try:
                self.rest_out.write({"recv_ts": now_vn().isoformat(), "source": "ssi.stream", "provider": PROVIDER,
                                     "universe": "vn30", "rows": rows})
            except OSError as e:  # lỗi ghi file một lần không được làm chết cả vòng ghi
                log.error("Ghi ảnh VN30 thất bại: %s", e)
                continue
            self.vn30_snaps += 1
            if not self._announced and in_trading_hours(now_vn()):
                self._announced = True
                await asyncio.to_thread(self.notifier.send, "Bắt đầu ghi phiên OK (SSI)",
                                        f"{now_vn():%d/%m %H:%M}: nhận sổ lệnh {len(rows)} mã VN30 từ SSI.")

    async def market_loop(self) -> None:
        if self.universe == "vn30":
            return
        loop = asyncio.get_running_loop()
        next_at = loop.time() + 5
        while now_vn() < self.stop_at:
            await asyncio.sleep(max(0.0, next_at - loop.time()))
            next_at += self.market_every
            rows = [compact_row(r, KEEP_FIELDS) for r in self.book.rows()]
            if not rows:
                continue
            try:
                await asyncio.to_thread(self.market_out.write, {"recv_ts": now_vn().isoformat(), "source": "ssi.stream",
                                                                "provider": PROVIDER, "rows": rows})
                self.market_snaps += 1
            except OSError as e:  # lỗi ghi file một lần không được làm chết cả vòng ghi
                log.error("Ghi ảnh toàn thị trường thất bại: %s", e)
                self.event("market_write_error", error=str(e))

    async def watchdog(self) -> None:
        """Trong giờ giao dịch mà >120 s không có tin nào: đăng ký lại; >300 s: kết nối lại. Báo qua thông báo Windows."""
        while now_vn() < self.stop_at:
            await asyncio.sleep(30)
            if not in_trading_hours(now_vn()):
                continue
            last = self.book.last_msg_ts
            stale = (time.monotonic() - last) if last else None
            if stale is not None and stale < 120:
                continue
            age = "từ đầu phiên" if stale is None else f"{stale:.0f} giây"
            self.event("stale", seconds=stale)
            log.error("Không nhận được tin nào %s -> đăng ký lại", age)
            try:
                if stale is None or stale > 300:
                    await self.stream.streaming.disconnect()
                    await self.stream.streaming.connect()
                await self.subscribe_all()
            except Exception as e:  # noqa: BLE001 - giám sát không được làm dừng bộ ghi
                log.error("Đăng ký lại thất bại: %s", e)
                self.event("resubscribe_error", error=str(e))
            if time.monotonic() - self._last_alert > 900:
                self._last_alert = time.monotonic()
                await asyncio.to_thread(self.notifier.send, "SSI: không nhận được dữ liệu",
                                        f"Không có tin mới {age}. Kiểm tra mạng, token/OTP và logs\\recorder.log.")

    def save_eod(self) -> None:
        if not self.book:
            return
        rows = self.book.rows(None)
        if not rows:
            return
        folder = self.s.data_dir / now_vn().strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "eod.json").write_text(json.dumps(
            {"saved_at": now_vn().isoformat(), "provider": PROVIDER, "vn30": self.vn30, "stocks": rows,
             "index_intraday": {}}, ensure_ascii=False), encoding="utf-8")

    async def run(self) -> None:
        from ssi_sdk import AsyncAuth, AsyncData, AsyncStream

        async with AsyncAuth(build_sdk_config(self.s)) as auth:
            self.auth = auth
            await self.authenticate(auth)
            async with AsyncData(auth) as data:
                await self.load_universe(data)
            async with AsyncStream(auth) as stream:
                self.stream = stream
                stream.streaming.on_data = self._on_data
                await stream.streaming.connect()
                self.event("connect", symbols=len(self.book.state))
                await self.subscribe_all()
                tasks = [asyncio.create_task(c) for c in (self.vn30_loop(), self.market_loop(), self.watchdog(),
                                                          self.master_loop())]
                try:
                    while now_vn() < self.stop_at:
                        await asyncio.sleep(1)
                finally:
                    for t in tasks:
                        t.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                    self.event("stop", vn30_snapshots=self.vn30_snaps, market_snapshots=self.market_snaps,
                               messages=self.book.msg_count)
                    self.save_eod()
                    for w in (self.rest_out, self.events):
                        w.close()
                    log.info("Dừng ghi. Ảnh VN30: %d, ảnh toàn thị trường: %d, tin stream: %d",
                             self.vn30_snaps, self.market_snaps, self.book.msg_count)
                    await asyncio.to_thread(
                        self.notifier.send,
                        "Kết thúc phiên (SSI)" if self.vn30_snaps >= 1000 else "Kết thúc phiên (SSI) - DỮ LIỆU ÍT",
                        f"{self.vn30_snaps} ảnh VN30, {self.market_snaps} ảnh toàn thị trường, "
                        f"{self.book.msg_count} tin stream.")


def run_sessions(settings: SsiSettings, n: int, otp: str | None, universe: str, vn30_every: float,
                 market_every: float) -> None:
    for i in range(1, n + 1):
        start, end = next_session_window(now_vn())
        if (start - now_vn()).total_seconds() > 0:
            log.info("Phiên %d/%d: chờ tới %s (không kết nối trong lúc chờ)", i, n, start.strftime("%a %d/%m %H:%M"))
            while (start - now_vn()).total_seconds() > 0:
                time.sleep(min(60.0, max(1.0, (start - now_vn()).total_seconds())))
        log.info("Phiên %d/%d: bắt đầu ghi, dừng lúc %s", i, n, end.strftime("%d/%m %H:%M"))
        try:
            asyncio.run(SsiRecorder(settings, end, vn30_every, market_every, otp if i == 1 else None, universe).run())
        except RuntimeError as e:  # xác thực thất bại: phiên này mất, các phiên sau vẫn thử
            log.error("Phiên %d/%d lỗi: %s", i, n, e)
            Notifier().send("SSI: không bắt đầu được phiên", str(e)[:240])
            time.sleep(60)
    log.info("Hoàn tất %d phiên.", n)


def main() -> None:
    ap = argparse.ArgumentParser(description="Ghi sổ lệnh cổ phiếu từ SSI FastConnect")
    ap.add_argument("--until", default="15:05", help="Giờ dừng (HH:MM, giờ Việt Nam)")
    ap.add_argument("--sessions", type=int, default=0, help="Tự ghi N phiên liên tiếp (thứ 2–6, 8:50–15:05)")
    ap.add_argument("--universe", choices=["all", "vn30"], default="all")
    ap.add_argument("--vn30-every", type=float, default=5.0)
    ap.add_argument("--market-every", type=float, default=60.0)
    ap.add_argument("--otp", default=None, help="Mã OTP của SSI nếu kênh stream yêu cầu (dùng một lần)")
    args = ap.parse_args()

    (ROOT / "logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(ROOT / "logs" / "recorder.log",
                                                                               encoding="utf-8")])
    try:
        settings = load_ssi_settings()
        if args.sessions > 0:
            run_sessions(settings, args.sessions, args.otp, args.universe, args.vn30_every, args.market_every)
        else:
            stop_at = parse_until(args.until)
            log.info("Bắt đầu ghi SSI, dừng lúc %s", stop_at.strftime("%Y-%m-%d %H:%M"))
            asyncio.run(SsiRecorder(settings, stop_at, args.vn30_every, args.market_every, args.otp,
                                    args.universe).run())
    except RuntimeError as e:
        print(f"LỖI: {e}")
    except KeyboardInterrupt:
        log.info("Người dùng dừng bằng Ctrl+C")


if __name__ == "__main__":
    main()
