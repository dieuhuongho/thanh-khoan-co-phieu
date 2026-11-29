"""Kiểm tra nhanh kết nối SSI FastConnect (đăng nhập, danh sách mã, 20 giây luồng dữ liệu)."""
from __future__ import annotations

import argparse
import asyncio

from .book import BookState, is_stock_symbol
from .config import build_sdk_config, load_ssi_settings


async def amain(otp: str | None) -> None:
    from ssi_sdk import APIError, AsyncAuth, AsyncData, AsyncStream, AuthenticationError
    from ssi_sdk.enums.market_data import Board

    try:
        s = load_ssi_settings()
    except RuntimeError as e:
        print(f"[1] {e}")
        return
    async with AsyncAuth(build_sdk_config(s)) as auth:
        try:
            await auth.authenticate(otp=otp or s.otp or None)
            print("[1] Đăng nhập SSI: OK")
        except (AuthenticationError, APIError) as e:
            print(f"[1] Đăng nhập THẤT BẠI: {e}")
            print("    Kiểm tra API Key/Secret; tài khoản đã được SSI kích hoạt FastConnect chưa; "
                  "kênh stream có thể cần --otp.")
            return
        try:
            async with AsyncData(auth) as data:
                boards = {}
                for b in (Board.HOSE, Board.HNX, Board.UPCOM):
                    items = [i for i in await data.market_data.get_securities_info_by_board(b) if is_stock_symbol(i.symbol)]
                    boards.update({i.symbol: b.value for i in items})
                    print(f"[2] {b.value}: {len(items)} cổ phiếu")
                vn30 = [i.symbol for i in await data.market_data.get_securities_info_by_index("VN30")]
                master = await data.market_data.get_master_data()
            print(f"    VN30: {len(vn30)} mã · giá trần/sàn/tham chiếu: {len(master)} dòng")
            if master:
                m = master[0]
                print(f"    Mẫu giá master thô: {m.symbol} trần {m.ceiling} sàn {m.floor} tham chiếu {m.ref_price}")
        except (APIError, AuthenticationError) as e:
            print(f"[2] Gọi REST thất bại: {e}")
            return

        sample = [x for x in ("HPG", "SHS", "ACB") if x in boards] or list(boards)[:3]
        state = BookState({x: boards[x] for x in sample}, s.quote_scale)
        state.set_master([(m.symbol, m.ceiling, m.floor, m.ref_price) for m in master])
        raw: dict[str, list] = {"QuoteMessage": [], "TradeMessage": [], "ForeignRoomMessage": []}

        def on_data(msg) -> None:
            name = type(msg).__name__
            if name in raw and len(raw[name]) < 2:
                raw[name].append(msg)
            state.apply(msg)

        print(f"[3] WebSocket: nghe {', '.join(sample)} trong 20 giây...")
        try:
            async with AsyncStream(auth) as stream:
                stream.streaming.on_data = on_data
                await stream.streaming.connect()
                await stream.streaming.subscribe_symbol_quote(sample)
                await stream.streaming.subscribe_symbol_trade(sample)
                await stream.streaming.subscribe_symbol_room(sample)
                await asyncio.sleep(20)
        except Exception as e:  # noqa: BLE001 - chẩn đoán: in mọi lỗi
            print(f"    LỖI stream: {type(e).__name__}: {e}")
            print("    Nếu báo thiếu quyền/OTP: chạy lại với --otp <mã OTP SSI>.")
            return
        print(f"    Nhận {state.msg_count} thông điệp.")
        if not state.msg_count:
            print("    (Không có tin: bình thường ngoài giờ giao dịch 9:00–14:45.)")
        for m in raw["QuoteMessage"][:1]:
            print(f"    QUOTE {m.symbol}: giá mua THÔ {m.bid_prices[:3]} · giá bán THÔ {m.ask_prices[:3]}")
        for m in raw["TradeMessage"][:1]:
            print(f"    TRADE {m.symbol}: giá khớp THÔ {m.price} · tổng KL {m.total_volume}")
        for row in state.rows():
            print(f"    -> {row['symbol']} đã quy về đồng: mua1 {row.get('bidPrice1')} bán1 {row.get('askPrice1')} "
                  f"tham chiếu {row.get('refPrice')} khớp {row.get('closePrice')}")
        print("    Đối chiếu: giá mua1/bán1 phải gần giá tham chiếu (cùng đơn vị đồng).")
        print("    Nếu sai đơn vị, đặt SSI_QUOTE_PRICE_SCALE=1 hoặc 1000 trong .env.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--otp", default=None)
    asyncio.run(amain(ap.parse_args().otp))


if __name__ == "__main__":
    main()
