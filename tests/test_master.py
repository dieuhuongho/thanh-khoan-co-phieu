import json

import numpy as np
import pandas as pd

from src.app import data as D
from src.ssi_api.master import save_master, to_mapping


def test_to_mapping_skips_symbols_without_reference_and_scales_thousands():
    m = to_mapping([("AAA", 11.0, 9.0, 10.0), ("BBB", 0, 0, 0), ("CCC", None, None, None)])
    assert set(m) == {"AAA"}  # BBB, CCC chưa có giá tham chiếu -> bỏ
    assert m["AAA"] == {"ceilingPrice": 11000.0, "floorPrice": 9000.0, "refPrice": 10000.0}  # nghìn đồng -> đồng
    dong = to_mapping([("AAA", 11000, 9000, 10000)])
    assert dong["AAA"]["refPrice"] == 10000.0
    assert to_mapping([("BBB", 0, 0, 0)]) == {}  # SSI chưa công bố: rỗng, để bộ ghi thử lại


def test_apply_master_fills_only_missing_prices(tmp_path):
    save_master(tmp_path, "2026-11-17", {"AAA": {"ceilingPrice": 11000.0, "floorPrice": 9000.0, "refPrice": 10000.0},
                                         "BBB": {"ceilingPrice": 22000.0, "floorPrice": 18000.0, "refPrice": 20000.0}})
    assert json.loads((tmp_path / "master.json").read_text(encoding="utf-8"))["day"] == "2026-11-17"
    df = pd.DataFrame({"symbol": ["AAA", "BBB", "ZZZ"], "closePrice": [10500.0, 19000.0, 5000.0],
                       "refPrice": [np.nan, 20500.0, np.nan]})  # BBB đã có sẵn -> giữ nguyên
    out = D.apply_master(df, tmp_path)
    assert out.loc[0, "refPrice"] == 10000.0 and out.loc[0, "ceilingPrice"] == 11000.0
    assert out.loc[1, "refPrice"] == 20500.0 and out.loc[1, "floorPrice"] == 18000.0
    assert np.isnan(out.loc[2, "refPrice"])  # mã không có trong master: để trống, không đoán
    assert D.apply_master(df, tmp_path / "khong_co").equals(df)  # chưa có master.json: giữ nguyên
