import gzip
import json

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
from src.analytics import forecast_live as FL  # noqa: E402
from src.analytics import forecast_replay as FR  # noqa: E402
from src.analytics import liquidity_ml as ML  # noqa: E402
from tests.test_forecast_replay import panel  # noqa: E402

DAY = "2026-11-18"
TZ = "Asia/Ho_Chi_Minh"


def ts(hhmm):
    return pd.Timestamp(f"{DAY} {hhmm}", tz=TZ)


@pytest.fixture(scope="module")
def train():
    p = panel()
    return ML.build_dataset(p[p["day"] < DAY])


@pytest.fixture(scope="module")
def model(train):
    return json.loads(json.dumps(FL.fit(train)))  # đi qua JSON như lúc dùng thật


@pytest.fixture(scope="module")
def today():
    p = panel()
    return p[p["day"] == DAY].reset_index(drop=True)


def test_fast_features_equal_training_features(today):
    """Đặc trưng tính nhanh phải trùng đặc trưng lúc huấn luyện, kể cả khi có NaN và thiếu phút."""
    p = today.copy()
    rng = np.random.default_rng(1)
    p.loc[rng.random(len(p)) < .1, "spread_bps"] = np.nan
    p = p[rng.random(len(p)) > .1]
    slow = FR.rows_at(ML.build_dataset(p), ts("10:30")).set_index("symbol").sort_index()
    fast = FL.features_at(p, ts("10:30")).set_index("symbol").sort_index()
    assert list(slow.index) == list(fast.index) and len(fast) > 30
    cols = [c for c in ML.FEATURES if c not in ("spr_thr", "dep_thr")]
    np.testing.assert_allclose(fast[cols].to_numpy(float), slow[cols].to_numpy(float), rtol=1e-9, atol=1e-9)


def test_json_model_equals_sklearn(train, model):
    lab = ML.label(train, ML.thresholds(train))
    lab = lab[lab["y"].notna()]
    pipe = ML.make_models()["Logistic"].fit(lab[ML.FEATURES], lab["y"])
    np.testing.assert_allclose(FL.probability(lab, model), pipe.predict_proba(lab[ML.FEATURES])[:, 1], rtol=1e-9)


def test_future_never_changes_live_picks(today, model):
    p = today.copy()
    p.loc[p["t"] > ts("10:30"), "spread_bps"] *= 40
    for q in (p, today[today["t"] <= ts("10:30")]):
        pd.testing.assert_frame_equal(FL.score(q, ts("10:30"), model).reset_index(drop=True),
                                      FL.score(today, ts("10:30"), model).reset_index(drop=True))


def test_forecast_and_check_of_earlier_forecast(today, model):
    now = today[today["t"] <= ts("10:30")]
    res = FL.forecast(now, model)
    cell = res["exchanges"]["HOSE"]
    assert cell["when"] == ts("10:30") and cell["check_when"] == ts("10:12")
    assert all(len(v) == 5 and all(r["y"] is None for r in v) for v in cell["top"].values())
    thr = ML.thresholds(ML.build_dataset(panel()[lambda d: d["day"] < DAY]))
    y = ML.label(ML.build_dataset(today), thr).set_index(["symbol", "t"])["y"]
    assert set(cell["check"]) == set(FL.METHODS)
    for rows in cell["check"].values():
        assert [r["y"] for r in rows] == [int(y[(r["symbol"], r["t"])]) for r in rows]
    assert res["exchanges"]["UPCOM"]["top"] == {} and res["exchanges"]["UPCOM"]["n"] == 3  # quá ít mã


def test_no_forecast_across_lunch_or_closing_auction():
    assert FL.valid_time(ts("10:00"), "HOSE") == ts("10:00")
    for last in ("11:29", "13:00"):
        t = FL.valid_time(ts(last), "HOSE")
        assert t == (ts("11:14") if last == "11:29" else ts("13:00"))
    assert FL.valid_time(ts("14:29"), "HOSE") == ts("14:14")
    assert FL.valid_time(ts("09:00"), "HOSE") is None or FL.valid_time(ts("09:00"), "HOSE") <= ts("09:00")


def test_is_current():
    assert FL.is_current(ts("10:00"), ts("10:02"))
    assert not FL.is_current(ts("10:00"), ts("10:04"))
    assert not FL.is_current(ts("11:14"), ts("12:00"))


def test_live_day_never_returns_a_training_day(tmp_path, model):
    for d in ("2026-11-16", "2026-11-17"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "rest_snapshots.jsonl").write_text("", encoding="utf-8")
    assert FL.live_day(model, tmp_path) is None
    (tmp_path / DAY).mkdir()
    assert FL.live_day(model, tmp_path) is None  # thư mục chưa có dữ liệu
    (tmp_path / DAY / "rest_snapshots.jsonl").write_text("", encoding="utf-8")
    assert FL.live_day(model, tmp_path) == DAY


def record(t, n):
    rows = [{"symbol": f"AA{i}", "exchangeCode": "HOSE", "bidPrice1": 20000 - 50 * (i + t.minute % 3), "bidVol1": 1000,
             "askPrice1": 20100, "askVol1": 900 + t.minute} for i in range(n)]
    return json.dumps({"recv_ts": t.isoformat(), "rows": rows}) + "\n"


def test_incremental_reading_equals_reading_everything(tmp_path):
    """Đọc dần (kể cả khi gặp dòng hoặc khối gzip ghi dở) phải cho cùng kết quả với đọc một lần."""
    folder = tmp_path / DAY
    folder.mkdir()
    gz, js = folder / FL.FILES[0], folder / FL.FILES[1]
    live = FL.LivePanel(DAY, tmp_path)
    assert live.update().empty
    for k in range(8):
        t = ts("10:00") + pd.Timedelta(minutes=k)
        member = gzip.compress(record(t + pd.Timedelta(seconds=40), 4).encode())
        line = "".join(record(t + pd.Timedelta(seconds=s), 2) for s in range(0, 60, 5)).encode()
        for path, data in ((gz, member), (js, line)):
            for piece in (data[:len(data) // 2], data[len(data) // 2:]):
                with open(path, "ab") as fh:
                    fh.write(piece)
                live.update()
    got = live.update()
    full = ML.load_panel([DAY], tmp_path)
    full = full[full["t"] <= got["t"].max()]
    key = ["symbol", "t"]
    assert got["t"].nunique() == 7 and not got.duplicated(key).any()  # phút cuối chưa kết thúc nên chưa được dùng
    pd.testing.assert_frame_equal(got.sort_values(key).reset_index(drop=True),
                                  full.sort_values(key).reset_index(drop=True), check_dtype=False)


def test_load_rejects_bad_model_files(tmp_path, model):
    path = tmp_path / "m.json"
    assert FL.load(path) is None
    FR.save(model, path)
    assert FL.load(path) == model
    FR.save({**model, "features": ["khac"]}, path)
    assert FL.load(path) is None
    path.write_text("{hỏng", encoding="utf-8")
    assert FL.load(path) is None
