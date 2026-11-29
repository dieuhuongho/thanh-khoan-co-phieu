import numpy as np
import pandas as pd
import pytest

from src.app import data as D


def _book(sym, exch, bid, ask, vol, traded):
    """Sổ lệnh 3 mức đơn giản: mỗi mức cách nhau 1 bước 100đ, cùng khối lượng `vol`."""
    r = {"symbol": sym, "exchange": exch, "closePrice": bid, "totalTradingVolume": traded / bid}
    for i in (1, 2, 3):
        r.update({f"bidPrice{i}": bid - 100 * (i - 1), f"bidVol{i}": vol,
                  f"askPrice{i}": ask + 100 * (i - 1), f"askVol{i}": vol})
    return r


def _view(rows):
    m = D.add_book_metrics(pd.DataFrame(rows)).set_index("symbol")
    return m.join(D.exit_cost(m, 1e9, "sell"))


@pytest.fixture
def view():
    rows = [_book(f"H{i:02d}", "HOSE", 20_000, 20_000 + 50 * (1 + i % 5), 10_000 * (1 + i), 1e9 * (1 + i))
            for i in range(20)]
    rows.append(_book("UPA", "UPCOM", 10_000, 10_500, 100, 1e7))
    return _view(rows)


def test_percentile_ranks_bounds_and_order(view):
    pr = D.percentile_ranks(view, "H19", "sell")  # sổ lệnh dày nhất -> độ sâu tốt hơn mọi mã cùng sàn
    assert pr["exchange_name"] == "HOSE" and pr["n_exchange"] == 20 and 2 <= pr["n_peers"] <= 5
    assert pr["depth"]["exchange"] == 1.0
    assert D.percentile_ranks(view, "H00", "sell")["depth"]["exchange"] == 0.0
    for k in ("spread", "depth", "cost"):
        assert 0.0 <= pr[k]["exchange"] <= 1.0
    assert D.percentile_ranks(view, "KHONGCO") == {}


def test_auto_peers_same_exchange_nearest_size(view):
    peers = D.auto_peers(view, "H10", 4)
    assert len(peers) == 4 and "H10" not in peers and "UPA" not in peers
    assert set(peers) == {"H09", "H11", "H08", "H12"}  # giá trị khớp gần H10 nhất


def test_cost_curve_rises_and_stops_when_book_runs_out(view):
    cc = D.cost_curve(view.loc["UPA"], "sell")  # chỉ 300 cp x ~10.000đ = ~3 triệu trong 3 mức
    assert len(cc) == 1 and not cc["full"].iloc[-1]  # mức 20 triệu đầu tiên đã hết chỗ -> dừng
    deep = D.cost_curve(view.loc["H19"], "sell")
    assert (deep["cost_bps"].diff().dropna() >= -1e-9).all()  # chi phí không giảm khi lệnh lớn hơn
    one_sided = view.loc["H00"].copy()
    one_sided["mid"] = np.nan
    assert D.cost_curve(one_sided).empty


def test_compare_table_shape_and_directions(view):
    t = D.compare_table(view, ["H01", "H19", "UPA"], pd.DataFrame(), "sell")
    assert {"metric", "better", "H01", "H19", "UPA", "UPA_full"} <= set(t.columns)
    row = t.set_index("metric").loc["Chi phí bán 1 tỷ (bps)"]
    assert row["better"] == "low" and not row["UPA_full"]
    assert t.set_index("metric").loc["Độ sâu mua 3 mức (tỷ)", "better"] == "high"
