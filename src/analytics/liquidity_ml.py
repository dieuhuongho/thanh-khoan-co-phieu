"""Dự báo "khô thanh khoản trong 15 phút tới" từ sổ lệnh (học có giám sát) + đánh giá walk-forward."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

HORIZON_MIN = 15
TOLERANCE_MIN = 3       # dòng "tương lai" phải nằm trong ±3 phút quanh t+15'
MIN_OBS_PER_DAY = 20    # mã có ít hơn số dòng này trong ngày thì bỏ (không đủ để dựng đặc trưng)
MIN_TRAIN_OBS = 30      # mã cần ít nhất chừng này dòng huấn luyện để có ngưỡng riêng
TOP_K = 5
FEATURES = ["spread_bps", "log_depth", "imbalance", "imb_abs", "spread_ma15", "spread_rel", "depth_rel",
            "imb_chg", "tod", "is_hnx", "is_upcom", "spr_thr", "dep_thr"]


# ------------------------------------------------------------------ dữ liệu -> bảng (mã, phút)
def load_panel(days: list[str] | None = None, base: Path | None = None) -> pd.DataFrame:
    """Bảng chỉ số theo (mã, phút) trong giờ khớp lệnh liên tục, nhiều ngày; cột 'day'."""
    from src.app import data as D

    base = base or D.DATA_DIR
    days = days or [d for d in sorted(D.available_days(base)) if (base / d / "rest_snapshots.jsonl").exists()
                    or (base / d / "market_snapshots.jsonl.gz").exists()]
    parts = []
    for d in days:
        raws = []
        for name in ("market_snapshots.jsonl.gz", "rest_snapshots.jsonl"):
            p = base / d / name
            if p.exists():
                r = D.intraday_from_rest(p, step_s=50.0)  # giữ mọi ảnh 60 giây; VN30 (5 giây) lấy ~1 ảnh/phút
                if not r.empty:
                    raws.append(r)
        if not raws:
            continue
        panel = D.intraday(pd.concat(raws, ignore_index=True))
        if panel.empty:
            continue
        panel["day"] = d
        parts.append(panel)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


# ------------------------------------------------------------------ đặc trưng (chỉ dùng quá khứ) + giá trị tương lai
def _one(g: pd.DataFrame) -> pd.DataFrame:
    """Đặc trưng cho một (mã, ngày), g đã sắp theo thời gian. Mọi đặc trưng chỉ phụ thuộc dữ liệu tới thời điểm t."""
    g = g.sort_values("t").copy()
    s = g.set_index("t")
    sp, dp, im = s["spread_bps"], np.log(s["depth_vnd"].clip(lower=1.0)), s["imbalance"]
    g["spread_nan"] = sp.isna().to_numpy().astype(float)
    g["log_depth"] = dp.to_numpy()
    g["imb_abs"] = im.abs().to_numpy()
    g["spread_ma15"] = sp.rolling("15min", min_periods=1).mean().to_numpy()
    g["spread_rel"] = (sp / sp.expanding(min_periods=1).median()).to_numpy()
    g["depth_rel"] = (dp - np.log(np.exp(dp).rolling("15min", min_periods=1).mean())).to_numpy()
    g["imb_chg"] = (im - im.rolling("5min", min_periods=1).mean()).to_numpy()
    minutes = (g["t"] - g["t"].dt.normalize()).dt.total_seconds() / 60.0
    g["tod"] = (minutes - 9 * 60).to_numpy()
    # giá trị tại t + 15' (chỉ dùng để dựng NHÃN, không bao giờ là đặc trưng)
    # ns kể từ epoch (UTC), đúng cho cả cột có múi giờ; as_unit("ns") vì pandas mới có thể lưu theo micro-giây
    ts = pd.DatetimeIndex(g["t"]).as_unit("ns").asi8.astype("int64")
    target = ts + HORIZON_MIN * 60 * 10**9
    idx = np.searchsorted(ts, target)
    best = np.full(len(g), -1)
    tol = TOLERANCE_MIN * 60 * 10**9
    for cand in (idx - 1, idx):
        ok = (cand >= 0) & (cand < len(g))
        d = np.where(ok, np.abs(ts[np.clip(cand, 0, len(g) - 1)] - target), np.iinfo(np.int64).max)
        better = ok & (d <= tol) & ((best < 0) | (d < np.abs(ts[np.clip(best, 0, len(g) - 1)] - target)))
        best = np.where(better, cand, best)
    has = best >= 0
    b = np.clip(best, 0, len(g) - 1)
    g["fut_exists"] = has
    g["fut_spread"] = np.where(has, g["spread_bps"].to_numpy()[b], np.nan)
    g["fut_log_depth"] = np.where(has, g["log_depth"].to_numpy()[b], np.nan)
    return g


def build_dataset(panel: pd.DataFrame) -> pd.DataFrame:
    if panel.empty:
        return panel
    n = panel.groupby(["symbol", "day"])["t"].transform("size")
    p = panel[n >= MIN_OBS_PER_DAY]
    if p.empty:  # mới ghi được vài phút: chưa mã nào đủ dữ liệu
        return pd.DataFrame()
    out = pd.concat([_one(g) for _, g in p.groupby(["symbol", "day"], sort=False)], ignore_index=True)
    out["is_hnx"] = (out["exchange"] == "HNX").astype(float)
    out["is_upcom"] = (out["exchange"] == "UPCOM").astype(float)
    return out


# ------------------------------------------------------------------ nhãn (ngưỡng chỉ từ tập huấn luyện)
def thresholds(train: pd.DataFrame, min_obs: int = MIN_TRAIN_OBS) -> pd.DataFrame:
    """P90 spread và P10 log độ sâu của từng mã, chỉ tính trên các dòng huấn luyện có sổ lệnh hai phía."""
    g = train[train["spread_bps"].notna()].groupby("symbol")
    t = pd.DataFrame({"n": g.size(), "thr_spread": g["spread_bps"].quantile(.90),
                      "thr_depth": g["log_depth"].quantile(.10)})
    return t[t["n"] >= min_obs].drop(columns="n")


def label(df: pd.DataFrame, thr: pd.DataFrame) -> pd.DataFrame:
    """Gắn nhãn y (1 = khô thanh khoản sau 15 phút) và điểm 'kém hiện tại' cho baseline."""
    d = df[df["spread_bps"].notna()].join(thr, on="symbol", how="inner")
    dry = (d["fut_spread"] > d["thr_spread"]) | (d["fut_log_depth"] < d["thr_depth"])
    one_sided_future = d["fut_exists"] & d["fut_spread"].isna()  # tương lai là sổ lệnh một phía (khóa thanh khoản)
    d["y"] = np.where(d["fut_exists"], (dry | one_sided_future).astype(float), np.nan)
    # baseline: mức độ kém thanh khoản HIỆN TẠI so với ngưỡng riêng của mã (càng cao càng kém)
    d["base_score"] = np.maximum((d["spread_bps"] / d["thr_spread"]).fillna(10.0),
                                 np.exp(d["thr_depth"] - d["log_depth"]))
    # đặc trưng "đang kém so với mức bình thường của CHÍNH mã" (ngưỡng chỉ từ các ngày huấn luyện, không nhìn tương lai)
    d["spr_thr"] = np.log(d["spread_bps"].clip(lower=1e-3) / d["thr_spread"].clip(lower=1e-3))
    d["dep_thr"] = d["log_depth"] - d["thr_depth"]
    return d


# ------------------------------------------------------------------ mô hình + thước đo
def make_models() -> dict:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return {
        "Logistic": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                  LogisticRegression(max_iter=500, C=1.0)),
        "GradientBoosting": HistGradientBoostingClassifier(max_depth=3, max_iter=120, learning_rate=.08,
                                                           random_state=0),
    }


def precision_at_k(test: pd.DataFrame, score: str, k: int = TOP_K) -> float:
    """Trung bình theo từng phút: trong k mã có điểm cao nhất, tỷ lệ mã thật sự khô thanh khoản."""
    vals = []
    for _, g in test.groupby("t"):
        if len(g) >= 2 * k:
            vals.append(g.nlargest(k, score)["y"].mean())
    return float(np.mean(vals)) if vals else float("nan")


@dataclass
class FoldResult:
    train_days: list[str]
    test_day: str
    n_train: int
    n_test: int
    base_rate: float
    metrics: dict = field(default_factory=dict)  # {mô hình: {"auc_pr":..., "p_at_5":..., "lift":...}}


def _score(test: pd.DataFrame, col: str) -> dict:
    from sklearn.metrics import average_precision_score

    ok = test[col].notna() & test["y"].notna()
    if ok.sum() < 20 or test.loc[ok, "y"].nunique() < 2:
        return {"auc_pr": float("nan"), "p_at_5": float("nan"), "lift": float("nan")}
    p5 = precision_at_k(test[ok], col)
    base = float(test.loc[ok, "y"].mean())
    return {"auc_pr": float(average_precision_score(test.loc[ok, "y"], test.loc[ok, col])), "p_at_5": p5,
            "lift": p5 / base if base > 0 else float("nan")}


def walk_forward(ds: pd.DataFrame, on_fold=None) -> dict:
    """Walk-forward theo ngày; nếu chỉ có 1 ngày thì chia theo thời gian (single_day=True: chỉ kiểm tra pipeline)."""
    # on_fold(train_days, test_day, rows, models): nhận mọi dòng của ngày kiểm tra (kể cả dòng chưa có nhãn) và các
    # mô hình vừa học từ những ngày trước đó. Dùng để xem lại dự báo theo ngày mà không phải huấn luyện lần nữa.
    days = sorted(ds["day"].unique())
    if len(days) >= 2:
        folds = [(days[:i], days[i]) for i in range(1, len(days))]
        single = False
    else:
        folds, single = [([days[0]], days[0])], True
    results: list[FoldResult] = []
    pooled = []
    for train_days, test_day in folds:
        if single:
            cut = ds["t"].quantile(.6)
            train_raw, test_raw = ds[ds["t"] <= cut], ds[ds["t"] > cut + pd.Timedelta(minutes=HORIZON_MIN)]
        else:
            train_raw, test_raw = ds[ds["day"].isin(train_days)], ds[ds["day"] == test_day]
        thr = thresholds(train_raw, 12 if single else MIN_TRAIN_OBS)  # 1 ngày: chuỗi ngắn, hạ ngưỡng chỉ để chạy thử
        train, test_all = label(train_raw, thr), label(test_raw, thr)
        train, test = train[train["y"].notna()], test_all[test_all["y"].notna()].copy()
        if len(train) < 200 or train["y"].nunique() < 2 or len(test) < 50:
            continue
        fr = FoldResult(train_days, test_day, len(train), len(test), float(test["y"].mean()))
        fr.metrics["Baseline (kém hiện tại)"] = _score(test, "base_score")
        models = make_models()
        for name, model in models.items():
            model.fit(train[FEATURES], train["y"])
            test[name] = model.predict_proba(test[FEATURES])[:, 1]
            fr.metrics[name] = _score(test, name)
        if on_fold is not None and not single:
            on_fold(train_days, test_day, test_all, models)
        results.append(fr)
        pooled.append(test)
    summary: dict = {}
    by_exchange: dict = {}
    if pooled:
        allp = pd.concat(pooled)
        summary = {"n_test": len(allp), "base_rate": float(allp["y"].mean())}
        for col in ["base_score", "Logistic", "GradientBoosting"]:
            summary["Baseline (kém hiện tại)" if col == "base_score" else col] = _score(allp, col)
        by_exchange = evaluate_by_exchange(allp)
    return {"status": "ok" if results else "insufficient", "single_day": single, "days": days,
            "folds": [fr.__dict__ for fr in results], "pooled": summary, "by_exchange": by_exchange,
            "horizon_min": HORIZON_MIN, "features": FEATURES}


def evaluate_by_exchange(scored: pd.DataFrame) -> dict:
    """Đánh giá riêng từng sàn trên cùng các dòng kiểm tra (mô hình vẫn là MỘT mô hình chung)."""
    out: dict = {}
    for ex, part in scored.groupby("exchange"):
        row = {"n_test": int(len(part)), "n_symbols": int(part["symbol"].nunique()), "base_rate": float(part["y"].mean())}
        for col, name in (("base_score", "Baseline (kém hiện tại)"), ("Logistic", "Logistic"),
                          ("GradientBoosting", "GradientBoosting")):
            row[name] = _score(part, col)
        out[str(ex)] = row
    return out


def logistic_coefficients(ds: pd.DataFrame) -> pd.Series:
    """Hệ số hồi quy logistic (đặc trưng đã chuẩn hóa) huấn luyện trên toàn bộ dữ liệu có nhãn: để giải thích."""
    single = ds["day"].nunique() < 2
    thr = thresholds(ds, 12 if single else MIN_TRAIN_OBS)
    d = label(ds, thr)
    d = d[d["y"].notna()]
    if len(d) < 50 or d["y"].nunique() < 2:
        raise ValueError("chưa đủ dòng có nhãn")
    model = make_models()["Logistic"]
    model.fit(d[FEATURES], d["y"])
    return pd.Series(model[-1].coef_[0], index=FEATURES).sort_values(key=np.abs, ascending=False)


def main() -> None:
    from src.common import ROOT

    panel = load_panel()
    if panel.empty:
        print("Chưa có dữ liệu sổ lệnh trong phiên trong data_raw.")
        return
    ds = build_dataset(panel)
    res = walk_forward(ds)
    print(f"Ngày dữ liệu: {', '.join(res['days'])} | {len(ds):,} dòng | {ds['symbol'].nunique()} mã")
    if res["single_day"]:
        print("⚠ Chỉ có 1 ngày: chia theo thời gian trong ngày, CHỈ để kiểm tra pipeline, không dùng làm kết quả.")
    if res["status"] != "ok":
        print("Chưa đủ dữ liệu có nhãn để đánh giá (cần thêm thời gian ghi).")
    else:
        print(f"Tỷ lệ 'khô thanh khoản' trong tập kiểm tra: {res['pooled']['base_rate']:.1%}  "
              f"({res['pooled']['n_test']:,} dòng)")
        print(f"{'Mô hình':26s} {'AUC-PR':>8s} {'P@5':>7s} {'Lift':>6s}")
        for name in ("Baseline (kém hiện tại)", "Logistic", "GradientBoosting"):
            m = res["pooled"][name]
            print(f"{name:26s} {m['auc_pr']:8.3f} {m['p_at_5']:7.1%} {m['lift']:6.2f}")
        print("\nTheo từng sàn (cùng một mô hình; Precision@5 tính trong từng sàn):")
        print(f"{'Sàn':8s} {'Mã':>5s} {'Dòng':>9s} {'Cơ sở':>7s} | {'P@5 base':>9s} {'P@5 logit':>10s} {'Lift':>6s}")
        for ex, m in res["by_exchange"].items():
            print(f"{ex:8s} {m['n_symbols']:5d} {m['n_test']:9,d} {m['base_rate']:7.1%} | "
                  f"{m['Baseline (kém hiện tại)']['p_at_5']:9.1%} {m['Logistic']['p_at_5']:10.1%} "
                  f"{m['Logistic']['lift']:6.2f}")
    out = ROOT / "data_clean"
    out.mkdir(exist_ok=True)
    (out / "ml_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    try:
        print("\nHệ số logistic (đã chuẩn hóa, theo độ lớn):")
        print(logistic_coefficients(ds).round(3).to_string())
    except Exception as e:  # noqa: BLE001 - phần giải thích không được làm hỏng kết quả chính
        print(f"(Không tính được hệ số: {e})")


if __name__ == "__main__":
    main()
