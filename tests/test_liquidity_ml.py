import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
from src.analytics import liquidity_ml as ML  # noqa: E402


def synthetic_panel(days=4, n_sym=40, seed=0):
    """Mỗi mã có 'trạng thái thanh khoản' AR(1) bền: spread cao thì độ sâu thấp và có xu hướng kéo dài."""
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(days):
        day = f"2026-11-{16 + d:02d}"
        times = pd.date_range(f"{day} 09:15", f"{day} 11:29", freq="1min", tz="Asia/Ho_Chi_Minh")
        for s in range(n_sym):
            base = rng.normal(2.8, .5)
            state = np.zeros(len(times))
            for i in range(1, len(times)):
                state[i] = .97 * state[i - 1] + rng.normal(0, .25)
            sp = np.exp(base + state)
            depth = np.exp(21 - .8 * state + rng.normal(0, .15, len(times)))
            rows.append(pd.DataFrame({
                "symbol": f"S{s:02d}", "exchange": "HNX" if s % 7 == 0 else "HOSE", "t": times, "spread_bps": sp,
                "depth_vnd": depth, "imbalance": np.tanh(rng.normal(0, 1, len(times))), "day": day}))
    return pd.concat(rows, ignore_index=True)


def test_features_are_causal():
    """Đặc trưng tại dòng t không đổi khi dữ liệu SAU t bị thay đổi (không nhìn trước tương lai)."""
    p = synthetic_panel(days=1, n_sym=2)
    g = p[p["symbol"] == "S00"].reset_index(drop=True)
    a = ML._one(g)
    g2 = g.copy()
    cut = 60
    g2.loc[cut + 1:, ["spread_bps", "depth_vnd", "imbalance"]] = [999.0, 1e3, 0.9]
    b = ML._one(g2)
    for col in ["spread_bps", "log_depth", "imbalance", "imb_abs", "spread_ma15", "spread_rel", "depth_rel", "imb_chg",
                "tod", "spread_nan"]:
        np.testing.assert_allclose(a.loc[:cut, col].to_numpy(), b.loc[:cut, col].to_numpy(), err_msg=col)


def test_future_values_align_to_15_minutes_ahead():
    p = synthetic_panel(days=1, n_sym=1)
    f = ML._one(p.reset_index(drop=True))
    i = 10
    assert f.loc[i, "fut_spread"] == pytest.approx(f.loc[i + 15, "spread_bps"])
    assert not f["fut_exists"].iloc[-10:].any()  # 10 phút cuối ngày: chưa có tương lai 15 phút


def test_thresholds_only_from_training_and_labels_follow_them():
    ds = ML.build_dataset(synthetic_panel())
    train, test = ds[ds["day"] != "2026-11-19"], ds[ds["day"] == "2026-11-19"]
    thr = ML.thresholds(train)
    ds2 = ds.copy()
    ds2.loc[ds2["day"] == "2026-11-19", "spread_bps"] *= 50  # thay đổi tập kiểm tra không được đổi ngưỡng
    pd.testing.assert_frame_equal(thr, ML.thresholds(ds2[ds2["day"] != "2026-11-19"]))
    lab = ML.label(test, thr)
    assert set(lab["y"].dropna().unique()) <= {0.0, 1.0} and lab["y"].notna().any()


def test_walk_forward_runs_and_models_beat_base_rate():
    ds = ML.build_dataset(synthetic_panel())
    res = ML.walk_forward(ds)
    assert res["status"] == "ok" and not res["single_day"]
    assert len(res["folds"]) == 3  # 4 ngày -> 3 lần huấn luyện/kiểm tra, mỗi lần chỉ học các ngày TRƯỚC ngày kiểm tra
    for f in res["folds"]:
        assert max(f["train_days"]) < f["test_day"]
    pooled = res["pooled"]
    for name in ("Baseline (kém hiện tại)", "Logistic", "GradientBoosting"):
        assert set(pooled[name]) == {"auc_pr", "p_at_5", "lift"}
    # dữ liệu giả lập có tính bền thanh khoản -> logistic phải hơn hẳn đoán ngẫu nhiên (AUC-PR > tỷ lệ dương cơ sở)
    assert pooled["Logistic"]["auc_pr"] > pooled["base_rate"] * 1.3
    assert pooled["Logistic"]["lift"] > 1.2


def test_by_exchange_scores_each_exchange_separately():
    p = synthetic_panel(n_sym=80)
    p["exchange"] = np.where(p["symbol"].str[1:].astype(int) < 50, "HOSE", "UPCOM")  # HOSE 50 mã, UPCOM 30 mã
    ds = ML.build_dataset(p)
    res = ML.walk_forward(ds)
    bx = res["by_exchange"]
    assert set(bx) == {"HOSE", "UPCOM"}
    assert bx["HOSE"]["n_symbols"] == 50 and bx["UPCOM"]["n_symbols"] == 30
    assert bx["HOSE"]["n_test"] + bx["UPCOM"]["n_test"] == res["pooled"]["n_test"]
    for m in bx.values():
        assert set(m["Logistic"]) == {"auc_pr", "p_at_5", "lift"} and 0 <= m["base_rate"] <= 1
    few = ML.evaluate_by_exchange(pd.DataFrame({"t": [1] * 6, "y": [1, 0, 1, 0, 0, 0], "symbol": list("abcdef"),
                                                "exchange": "HNX", "base_score": range(6), "Logistic": range(6),
                                                "GradientBoosting": range(6)}))
    assert np.isnan(few["HNX"]["Logistic"]["p_at_5"])  # sàn quá ít mã: NaN, không ra số đẹp giả


def test_single_day_is_flagged_as_smoke_test():
    ds = ML.build_dataset(synthetic_panel(days=1, n_sym=40))
    res = ML.walk_forward(ds)
    assert res["single_day"] is True


def test_precision_at_k():
    df = pd.DataFrame({"t": [1] * 12, "y": [1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                       "s": [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1]})
    assert ML.precision_at_k(df, "s", k=5) == pytest.approx(3 / 5)


def test_too_little_data_gives_empty_dataset():
    p = synthetic_panel(days=1, n_sym=2)
    assert ML.build_dataset(p.groupby("symbol").head(5)).empty  # mới ghi 5 phút: bảng rỗng, không văng lỗi
