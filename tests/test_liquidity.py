import math

import pandas as pd
import pytest

from src.finance.liquidity import add_book_metrics, robust_z, simulate_market_order, tick_size_hose


def test_tick_size_hose():
    assert tick_size_hose(9_990) == 10
    assert tick_size_hose(10_000) == 50
    assert tick_size_hose(49_950) == 50
    assert tick_size_hose(50_000) == 100


def test_spread_ticks_across_hose_price_bands():
    """Giá mua và giá bán ở hai bậc giá HOSE khác nhau (ca thật: ITD ngày 27/11/2026)."""
    from src.finance.market import tick_count

    assert tick_count(9_810, 10_500) == 29          # 19 bước 10đ + 10 bước 50đ
    assert tick_count(49_950, 50_100) == 2          # 1 bước 50đ + 1 bước 100đ
    assert tick_count(20_400, 20_450) == 1          # cùng bậc: như cũ
    assert tick_count(9_800, 10_500, "UPCOM") == 7  # HNX/UPCOM: luôn 100đ

    def row(bid, ask):
        r = {f"{s}{k}{i}": math.nan for s in ("bid", "ask") for k in ("Price", "Vol") for i in (1, 2, 3)}
        return {**r, "bidPrice1": bid, "bidVol1": 100, "askPrice1": ask, "askVol1": 100, "exchange": "HOSE"}

    m = add_book_metrics(pd.DataFrame([row(9_810, 10_500), row(10_500, 9_810), row(20_000, 20_000)]))
    assert m.loc[0, "spread_ticks"] == 29
    assert m.loc[1, "spread_ticks"] < 0 and m.loc[2, "spread_ticks"] == 0  # sổ lệnh chéo/bằng giá vẫn bị soát ra


def test_fill_within_first_level():
    # mid 29.775; mua 10 triệu ở mức bán 1 = 29.800 -> 335 cp, VWAP 29.800
    f = simulate_market_order([(29_800, 4_000), (29_850, 342_000)], 10_000_000, mid=29_775)
    assert f.vwap == 29_800
    assert f.fully_filled
    assert f.cost_bps == pytest.approx((29_800 - 29_775) / 29_775 * 1e4)


def test_fill_walks_levels():
    # 100 cp ở 10.000 rồi 100 cp ở 10.100: lệnh 2.010.000đ khớp hết 2 mức
    f = simulate_market_order([(10_000, 100), (10_100, 100)], 2_010_000, mid=9_950)
    assert f.filled_value == 2_010_000
    assert f.vwap == pytest.approx(10_050)
    assert f.fully_filled


def test_book_too_thin_is_flagged():
    f = simulate_market_order([(10_000, 100), (10_100, 100), (10_200, 100)], 1e9, mid=9_950)
    assert not f.fully_filled
    assert f.filled_value == 100 * (10_000 + 10_100 + 10_200)


def test_empty_book():
    f = simulate_market_order([(math.nan, math.nan)], 1e6, mid=10_000)
    assert math.isnan(f.vwap) and not f.fully_filled


def test_book_metrics_one_sided_book_gives_nan_spread():
    df = pd.DataFrame(
        [
            {**{f"{s}{k}{i}": math.nan for s in ("bid", "ask") for k in ("Price", "Vol") for i in (1, 2, 3)},
             "bidPrice1": 29_750, "bidVol1": 1_000, "askPrice1": 29_800, "askVol1": 2_000},
            {**{f"{s}{k}{i}": math.nan for s in ("bid", "ask") for k in ("Price", "Vol") for i in (1, 2, 3)},
             "bidPrice1": 31_900, "bidVol1": 50_000},  # giá trần, bên bán trống
        ]
    )
    m = add_book_metrics(df)
    assert m.loc[0, "spread_ticks"] == pytest.approx(1.0)
    assert m.loc[0, "imbalance"] == pytest.approx((29_750_000 - 59_600_000) / (29_750_000 + 59_600_000))
    assert math.isnan(m.loc[1, "spread_bps"])


def test_robust_z_ignores_outlier_in_reference():
    ref = pd.Series([10, 11, 9, 10, 10, 1000])
    z = robust_z(pd.Series([10.0]), ref)
    assert abs(z.iloc[0]) < 1
