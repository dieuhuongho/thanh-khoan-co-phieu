import numpy as np
import pandas as pd

from src.app import data as D


def _view():
    nan = np.nan
    return pd.DataFrame({
        "exchange": ["HOSE", "HNX", "UPCOM", "HOSE"],
        "bidPrice1": [20_000, nan, 10_000, 30_000], "askPrice1": [20_050, 15_000, 10_100, 30_050],
        "closePrice": [20_000, 15_000, 10_000, 30_000], "ceilingPrice": [21_400, 16_500, 11_500, 32_100],
        "floorPrice": [18_600, 13_500, 8_500, 27_900],
        "spread_bps": [25.0, nan, 99.5, 16.7], "cost_bps": [12.0, nan, 80.0, 8.0],
        "filled_vnd": [1e9, 0.0, 2.5e8, 1e9], "full": [True, False, False, True]},
        index=pd.Index(["AAA", "BBB", "CCC", "DDD"], name="symbol"))


def _intra(sym, values):
    t = pd.date_range("2026-11-20 09:15", periods=len(values), freq="1min", tz="Asia/Ho_Chi_Minh")
    return pd.DataFrame({"symbol": sym, "t": t, "spread_bps": values})


def test_alert_kinds_and_reasons():
    intra = pd.concat([_intra("AAA", [10.0] * 40),            # 25 bps hiện tại > P90 = 10 -> bất thường
                       _intra("DDD", [16.7] * 40),            # bằng P90 -> không cảnh báo
                       _intra("CCC", [5.0] * 10)])            # chỉ 10 phút dữ liệu -> chưa đủ để tính P90
    al = D.alerts(_view(), intra, 1e9, "sell")
    kinds = {k: set(g["symbol"]) for k, g in al.groupby("kind")}
    assert kinds["Spread bất thường"] == {"AAA"}
    assert kinds["Khóa thanh khoản"] == {"BBB"}                # không có người mua
    assert kinds["Không đủ chỗ"] == {"CCC"}
    assert al.loc[al["symbol"] == "CCC", "reason"].iloc[0] == "3 mức giá chỉ khớp 250 triệu / 1 tỷ (25%)"
    assert set(al["exchange"]) <= {"HOSE", "HNX", "UPCOM"}


def test_alerts_buy_side_and_empty_inputs():
    al = D.alerts(_view(), pd.DataFrame(), 1e9, "buy")
    assert "BBB" not in set(al.loc[al["kind"] == "Khóa thanh khoản", "symbol"])  # chiều mua: BBB vẫn có người bán
    assert "Spread bất thường" not in set(al["kind"])  # không có dữ liệu trong ngày -> không đoán
    empty = D.alerts(_view().iloc[[0, 3]], pd.DataFrame(), 1e9)
    assert empty.empty and list(empty.columns) == ["symbol", "exchange", "kind", "reason", "score"]
