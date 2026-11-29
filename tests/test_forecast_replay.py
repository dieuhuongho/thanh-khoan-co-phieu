import json

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
from src.analytics import forecast_replay as FR  # noqa: E402
from src.analytics import liquidity_ml as ML  # noqa: E402
from tests.test_liquidity_ml import synthetic_panel  # noqa: E402


def panel():
    """3 ngày: HOSE 25 mã, HNX 12 mã, UPCOM 3 mã (quá ít để xếp hạng)."""
    p = synthetic_panel(days=3, n_sym=40)
    i = p["symbol"].str[1:].astype(int)
    p["exchange"] = np.select([i < 25, i < 37], ["HOSE", "HNX"], "UPCOM")
    return p


@pytest.fixture(scope="module")
def result():
    return FR.build(ML.build_dataset(panel()))


def picks(res, day, hhmm):
    """{(sàn, cách): [mã]}, chỉ lấy danh sách chọn, không lấy kết quả thật."""
    return {(ex, m): [(r["symbol"], r["score"]) for r in top]
            for ex, cell in res["replay"][day]["times"][hhmm].items() for m, top in cell["top"].items()}


def test_replay_learns_only_from_earlier_days(result):
    assert sorted(result["replay"]) == ["2026-11-17", "2026-11-18"]  # ngày đầu tiên không có gì để học
    for day, info in result["replay"].items():
        assert max(info["train_days"]) < day
    assert result["replay"]["2026-11-18"]["train_days"] == ["2026-11-16", "2026-11-17"]


def test_top5_per_exchange_for_each_method_and_small_exchange_not_ranked(result):
    cells = result["replay"]["2026-11-18"]["times"]["10:00"]
    for ex in ("HOSE", "HNX"):
        assert set(cells[ex]["top"]) == set(FR.METHODS)
        for top in cells[ex]["top"].values():
            scores = [r["score"] for r in top]
            assert len(top) == 5 and scores == sorted(scores, reverse=True)
            assert all(r["t"] <= "10:00" and r["y"] in (0, 1, None) for r in top)
    assert cells["UPCOM"]["n"] == 3 and cells["UPCOM"]["top"] == {}


def test_changing_future_never_changes_the_picks(result):
    """Đổi dữ liệu SAU 10:00 ngày 17/11 và cả ngày 18/11: danh sách lúc 10:00 ngày 17/11 phải giữ nguyên."""
    p = panel()
    future = p["t"] > pd.Timestamp("2026-11-17 10:00", tz="Asia/Ho_Chi_Minh")
    p.loc[future, "spread_bps"] *= 40
    p.loc[future, "depth_vnd"] /= 40
    changed = FR.build(ML.build_dataset(p))
    a, b = picks(result, "2026-11-17", "10:00"), picks(changed, "2026-11-17", "10:00")
    assert a.keys() == b.keys() and a
    for k in a:
        assert [s for s, _ in a[k]] == [s for s, _ in b[k]]
        np.testing.assert_allclose([v for _, v in a[k]], [v for _, v in b[k]], rtol=1e-9)


def test_missing_outcome_is_unknown_and_stays_in_the_list(result):
    """Mất dữ liệu sau thời điểm dự báo: mã vẫn nằm trong danh sách với kết quả 'chưa rõ', không bị loại bỏ."""
    p = panel()
    gap = (p["t"] > pd.Timestamp("2026-11-18 10:00", tz="Asia/Ho_Chi_Minh")) & (p["day"] == "2026-11-18")
    res = FR.build(ML.build_dataset(p[~gap]))
    assert picks(res, "2026-11-18", "10:00") == picks(result, "2026-11-18", "10:00")
    cell = res["replay"]["2026-11-18"]["times"]["10:00"]["HOSE"]
    top = cell["top"]["Logistic"]
    assert [r["y"] for r in top] == [None] * 5 and cell["n_known"] == 0 and cell["dry_rate"] is None
    assert FR.hits(top) == (0, 0)


def test_stored_outcome_matches_the_label(result):
    ds = ML.build_dataset(panel())
    thr = ML.thresholds(ds[ds["day"] < "2026-11-18"])
    lab = ML.label(ds[ds["day"] == "2026-11-18"], thr)
    at = lab[lab["t"] == pd.Timestamp("2026-11-18 10:00", tz="Asia/Ho_Chi_Minh")].set_index("symbol")["y"]
    for cell in result["replay"]["2026-11-18"]["times"]["10:00"].values():
        for top in cell["top"].values():
            assert all(r["y"] == at[r["symbol"]] for r in top)


def test_callback_does_not_change_evaluation_and_totals_count_everything(result):
    plain = FR.clean(ML.walk_forward(ML.build_dataset(panel())))
    assert plain["pooled"] == result["evaluation"]["pooled"]
    for m in FR.METHODS:
        lists = [c["top"][m] for d in result["replay"].values() for cs in d["times"].values()
                 for c in cs.values() if m in c["top"]]
        tot = result["replay_totals"][m]
        assert tot == {"right": sum(FR.hits(x)[0] for x in lists), "known": sum(FR.hits(x)[1] for x in lists),
                       "lists": len(lists), "picks": sum(map(len, lists)),
                       "already_dry": sum(r["now_dry"] for x in lists for r in x)}


def test_now_dry_means_already_past_own_threshold(result):
    ds = ML.build_dataset(panel())
    thr = ML.thresholds(ds[ds["day"] < "2026-11-18"])
    lab = ML.label(ds[ds["day"] == "2026-11-18"], thr)
    at = lab[lab["t"] == pd.Timestamp("2026-11-18 10:00", tz="Asia/Ho_Chi_Minh")].set_index("symbol")
    dry = (at["spread_bps"] > at["thr_spread"]) | (at["log_depth"] < at["thr_depth"])
    for cell in result["replay"]["2026-11-18"]["times"]["10:00"].values():
        for top in cell["top"].values():
            assert all(r["now_dry"] == bool(dry[r["symbol"]]) for r in top)


def test_save_load_strict_json_and_rejects_bad_files(result, tmp_path):
    path = tmp_path / "results" / "forecast.json"
    assert FR.load(path) is None  # chưa có file
    FR.save(result, path)
    assert "NaN" not in path.read_text(encoding="utf-8")
    assert FR.load(path) == json.loads(json.dumps(result))
    path.write_text("{hỏng", encoding="utf-8")
    assert FR.load(path) is None
    path.write_text(json.dumps({"version": FR.VERSION + 1}), encoding="utf-8")
    assert FR.load(path) is None
    assert FR.clean({"a": float("nan"), "b": np.float64(1.5), "c": (np.int64(2),)}) == {"a": None, "b": 1.5, "c": [2]}


def test_train_button_hidden_on_linux_unless_enabled(monkeypatch):
    monkeypatch.delenv("NA01_ALLOW_TRAIN", raising=False)
    monkeypatch.setattr(FR.sys, "platform", "linux")
    assert not FR.training_allowed()
    monkeypatch.setattr(FR.sys, "platform", "win32")
    assert FR.training_allowed()
    monkeypatch.setenv("NA01_ALLOW_TRAIN", "0")
    assert not FR.training_allowed()
    monkeypatch.setattr(FR.sys, "platform", "linux")
    monkeypatch.setenv("NA01_ALLOW_TRAIN", "1")
    assert FR.training_allowed()
