"""Nguồn SSI: dựng sổ lệnh từ thông điệp stream (mẫu lấy từ tài liệu SSI) và xuất đúng lược đồ chuẩn của dự án."""
import json
from datetime import datetime

import pytest

pytest.importorskip("ssi_sdk")
from ssi_sdk.models import ForeignRoomMessage, QuoteMessage, TradeMessage  # noqa: E402

from src.app import data as D  # noqa: E402
from src.common import VN_TZ  # noqa: E402
from src.data.parse import build_book  # noqa: E402
from src.ssi_api.book import KEEP_FIELDS, BookState, PriceScaler, compact_row, is_stock_symbol  # noqa: E402


def quote(sym, bids, asks):
    return QuoteMessage.from_dict({"s": sym, "t": "2026/11/16 10:00:00", "bids": bids, "asks": asks})


def test_is_stock_symbol_filters_warrants_etf_bonds():
    assert is_stock_symbol("HPG") and is_stock_symbol("SHS") and is_stock_symbol("A32")
    assert not is_stock_symbol("CHPG2501") and not is_stock_symbol("E1VFVN30") and not is_stock_symbol("")


def test_quote_prices_in_thousands_are_scaled_to_dong():
    st = BookState({"SSI": "HOSE"})
    st.set_master([("SSI", 48.5, 42.2, 45.35)])  # master cũng ở nghìn đồng -> hiệu chỉnh tự động
    assert st.scaler.master_factor == 1000.0
    st.apply(quote("SSI", [["45.45", "3200"], ["45.40", "1500"], ["45.35", "4200"], ["45.30", "9"]],
                   [["45.50", "2800"], ["45.55", "1900"]]))
    row = st.rows()[0]
    assert row["bidPrice1"] == 45_450 and row["bidVol1"] == 3200 and row["bidPrice3"] == 45_350
    assert row["askPrice1"] == 45_500 and row["askPrice3"] is None and row["askVol3"] is None
    assert "bidPrice4" not in row  # chỉ giữ 3 mức
    assert row["refPrice"] == 45_350 and row["exchangeCode"] == "HOSE"


def test_penny_price_not_scaled_when_feed_is_in_dong():
    """Ca thật 17/11/2026: thiếu giá tham chiếu, giá 100đ của DKC bị hiểu nhầm thành 100.000đ."""
    st = BookState({"HPG": "HOSE", "DKC": "UPCOM"})  # không gọi set_master: chưa có giá tham chiếu
    st.apply(quote("HPG", [["20400", "100"]], [["20450", "100"]]))  # luồng tính bằng đồng
    st.apply(quote("DKC", [["200", "500"], ["100", "900"]], []))
    row = next(r for r in st.rows() if r["symbol"] == "DKC")
    assert row["bidPrice1"] == 200 and row["bidPrice2"] == 100
    assert PriceScaler("auto").price("45.4", None) == 45_400  # luồng nghìn đồng vẫn được quy đổi


def test_prices_already_in_dong_are_untouched():
    st = BookState({"HPG": "HOSE"})
    st.set_master([("HPG", 31_900, 27_800, 29_850)])
    assert st.scaler.master_factor == 1.0
    st.apply(quote("HPG", [["29750", "293000"]], [["29800", "4000"]]))
    assert st.rows()[0]["bidPrice1"] == 29_750


def test_forced_scale_modes():
    assert PriceScaler("1000").price("45.45", None) == 45_450
    assert PriceScaler("1").price("45.45", None) == 45.45
    assert PriceScaler("auto").price("45.45", None) == 45_450  # không có giá tham chiếu: giá < 200 hiểu là nghìn đồng


def test_trade_and_foreign_room_fields():
    st = BookState({"SSI": "HOSE"})
    st.set_master([("SSI", 48_500, 42_200, 45_350)])
    st.apply(quote("SSI", [["45450", "100"]], [["45500", "100"]]))
    st.apply(TradeMessage.from_dict({"s": "SSI", "t": "x", "p": "45500", "q": "1000", "a": "45350", "si": "B",
                                     "o": "45000", "h": "45800", "l": "44900", "v": "1250000"}))
    st.apply(ForeignRoomMessage.from_dict({"s": "SSI", "t": "x", "tr": "1500000", "cr": "980000", "bq": "5000",
                                           "bv": "227500000", "sq": "3000", "sv": "136500000"}))
    r = st.rows()[0]
    assert r["closePrice"] == 45_500 and r["totalTradingVolume"] == 1_250_000 and r["highPrice"] == 45_800
    assert r["foreignRoom"] == 1_500_000 and r["foreignRemain"] == 980_000
    assert r["foreignNetValue"] == 227_500_000 - 136_500_000


def test_unknown_symbols_ignored_and_rows_need_a_book():
    st = BookState({"HPG": "HOSE", "ACB": "HOSE"})
    assert not st.apply(quote("CHPG2501", [["1", "1"]], [["2", "1"]]))
    assert "CHPG2501" in st.unknown_symbols
    st.apply(quote("HPG", [["29750", "10"]], [["29800", "10"]]))
    assert [r["symbol"] for r in st.rows()] == ["HPG"]  # ACB chưa có quote: không xuất dòng rỗng


def test_empty_side_clears_levels_for_limit_up_locked_book():
    st = BookState({"HPG": "HOSE"})
    st.apply(quote("HPG", [["31900", "5000000"]], [["32000", "1"]]))
    st.apply(quote("HPG", [["31900", "5000000"]], []))  # trần: không còn người bán
    r = st.rows()[0]
    assert r["askPrice1"] is None and r["askVol1"] is None and r["bidPrice1"] == 31_900


def test_rows_roundtrip_through_parser_and_dashboard(tmp_path):
    st = BookState({"HPG": "HOSE", "SHS": "HNX"})
    st.set_master([("HPG", 31_900, 27_800, 29_850), ("SHS", 16_500, 13_500, 15_000)])
    st.apply(quote("HPG", [["29750", "293000"], ["29700", "208800"]], [["29800", "4000"], ["29850", "342000"]]))
    st.apply(quote("SHS", [["15000", "1000"]], [["15100", "2000"]]))
    rows = [compact_row(r, KEEP_FIELDS) for r in st.rows()]

    ts = datetime(2026, 11, 16, 10, 0, tzinfo=VN_TZ)
    df = build_book((ts, r) for r in rows)
    assert set(df["symbol"]) == {"HPG", "SHS"}
    assert df.set_index("symbol").loc["SHS", "exchange"] == "HNX"

    day = tmp_path / "2026-11-16"
    day.mkdir()
    (day / "latest_market.json").write_text(json.dumps(
        {"recv_ts": ts.isoformat(), "provider": "SSI FastConnect", "rows": rows}), encoding="utf-8")
    loaded, _ = D.load("2026-11-16", tmp_path)
    m = D.snapshot_metrics(loaded)
    assert m.loc["HPG", "spread_ticks"] == 1  # 50đ trên HOSE (giá 20.000–<50.000) = 1 bước
    assert m.loc["SHS", "spread_ticks"] == 1  # 100đ trên HNX = 1 bước
