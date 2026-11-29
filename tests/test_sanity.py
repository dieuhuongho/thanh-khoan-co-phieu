import math

import pandas as pd

from src.analytics.sanity import invariant_results
from src.finance.liquidity import add_book_metrics


def _book(**kw):
    row = {f"{s}{k}{i}": math.nan for s in ("bid", "ask") for k in ("Price", "Vol") for i in (1, 2, 3)}
    row.update({"symbol": "HPG", "floorPrice": 19_600, "ceilingPrice": 22_500})
    row.update(kw)
    return row


def _metrics(rows):
    return add_book_metrics(pd.DataFrame(rows)).set_index("symbol")


def test_all_seven_invariants_reported_and_pass_on_clean_book():
    m = _metrics([_book(bidPrice1=21_050, bidVol1=1_000, bidPrice2=21_000, bidVol2=2_000, bidPrice3=20_950, bidVol3=3_000,
                        askPrice1=21_100, askVol1=1_000, askPrice2=21_150, askVol2=2_000, askPrice3=21_200, askVol3=3_000)])
    res = invariant_results(m)
    assert len(res) == 7
    assert all(ok for _, ok, _ in res)


def test_crossed_and_out_of_band_book_fail():
    m = _metrics([_book(bidPrice1=21_150, bidVol1=1_000, askPrice1=21_100, askVol1=1_000,
                        askPrice2=23_000, askVol2=500)])  # chéo + vượt trần
    failed = {name for name, ok, _ in invariant_results(m) if not ok}
    assert "bid1 < ask1 ở sổ lệnh 2 phía" in failed
    assert "mọi mức giá nằm trong [sàn, trần]" in failed
