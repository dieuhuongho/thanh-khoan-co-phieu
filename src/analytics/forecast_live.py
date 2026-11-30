"""Dự báo từ dữ liệu mới nhất: mô hình học sẵn từ các phiên trước, chấm điểm sổ lệnh của phiên đang ghi."""
from __future__ import annotations

import json
import threading
import zlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src.analytics import forecast_replay as FR
from src.analytics import liquidity_ml as ML
from src.app import data as D
from src.common import ROOT, now_vn
from src.finance.market import session_from_clock

MODEL_PATH = ROOT / "results" / "live_model.json"
VERSION = 1
METHODS = {"Logistic": "Logistic", "Baseline": "base_score"}
SETTLE_S = 5  # chờ thêm vài giây để chắc chắn một phút đã ghi xong ở cả hai file
FILES = ("market_snapshots.jsonl.gz", "rest_snapshots.jsonl")


# ------------------------------------------------------------------ mô hình học sẵn (lưu JSON, không dùng pickle)
def fit(ds: pd.DataFrame) -> dict:
    """Học ngưỡng riêng từng mã và mô hình logistic từ các phiên đã xong; trả về dict lưu được thành JSON."""
    thr = ML.thresholds(ds)
    train = ML.label(ds, thr)
    train = train[train["y"].notna()]
    pipe = ML.make_models()["Logistic"].fit(train[ML.FEATURES], train["y"])
    imputer, scaler, logit = pipe[0], pipe[1], pipe[2]
    return {"version": VERSION, "trained_at": now_vn().isoformat(timespec="seconds"),
            "train_days": sorted(ds["day"].unique()), "n_train": len(train), "features": ML.FEATURES,
            "horizon_min": ML.HORIZON_MIN, "median": imputer.statistics_.tolist(), "mean": scaler.mean_.tolist(),
            "scale": scaler.scale_.tolist(), "coef": logit.coef_[0].tolist(), "intercept": float(logit.intercept_[0]),
            "thresholds": {s: [float(a), float(b)] for s, a, b in thr[["thr_spread", "thr_depth"]].itertuples()}}


def load(path: Path = MODEL_PATH) -> dict | None:
    """Đọc mô hình đã lưu; None nếu chưa có, file hỏng, khác phiên bản hoặc khác bộ đặc trưng."""
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = isinstance(m, dict) and m.get("version") == VERSION and m.get("features") == ML.FEATURES
    return m if ok else None


def probability(x: pd.DataFrame, model: dict) -> np.ndarray:
    """Xác suất theo logistic, giống predict_proba của scikit-learn."""
    v = x[model["features"]].to_numpy(float)
    v = np.where(np.isnan(v), np.array(model["median"]), v)
    z = (v - np.array(model["mean"])) / np.array(model["scale"])
    return 1.0 / (1.0 + np.exp(-(z @ np.array(model["coef"]) + model["intercept"])))


# ------------------------------------------------------------------ đọc dần dữ liệu phiên đang ghi
class LivePanel:
    """Bảng (mã, phút) của một ngày; mỗi lần update() chỉ đọc phần mới ghi và chỉ thêm những phút đã kết thúc."""

    def __init__(self, day: str, base: Path = D.DATA_DIR):
        self.day, self.folder = day, base / day
        self.offset = {name: 0 for name in FILES}
        self.state: dict[str, dict] = {name: {} for name in FILES}
        self.pending = pd.DataFrame()
        self.panel = pd.DataFrame()
        self.lock = threading.Lock()  # nhiều người có thể mở dashboard cùng lúc

    def _new_lines(self, name: str):
        path = self.folder / name
        if not path.exists():
            return
        with open(path, "rb") as fh:
            fh.seek(self.offset[name])
            if not name.endswith(".gz"):
                for raw in fh:
                    if not raw.endswith(b"\n"):  # dòng đang ghi dở, để lần sau đọc
                        return
                    self.offset[name] += len(raw)
                    yield raw.decode("utf-8", "ignore")
                return
            data = fh.read()
        while data:  # mỗi ảnh toàn thị trường là một khối gzip riêng
            unzip = zlib.decompressobj(31)
            try:
                text = unzip.decompress(data)
            except zlib.error:
                return
            if not unzip.eof:  # khối đang ghi dở, để lần sau đọc
                return
            self.offset[name] += len(data) - len(unzip.unused_data)
            data = unzip.unused_data
            yield from text.decode("utf-8", "ignore").splitlines()

    def update(self) -> pd.DataFrame:
        with self.lock:
            parts = [self.pending] + [D.intraday_from_lines(self._new_lines(n), 50.0, self.state[n]) for n in FILES]
            parts = [p for p in parts if not p.empty]
            if not parts:
                return self.panel
            raw = pd.concat(parts, ignore_index=True)
            newest = max(s["seen"] for s in self.state.values() if "seen" in s)
            cutoff = pd.Timestamp(newest - pd.Timedelta(seconds=SETTLE_S)).floor("min")
            done = pd.to_datetime(raw["recv_ts"]) < cutoff
            self.pending = raw[~done]
            new = D.intraday(raw[done])
            if not new.empty:
                new["day"] = self.day
                self.panel = new if self.panel.empty else pd.concat([self.panel, new], ignore_index=True)
            return self.panel


# ------------------------------------------------------------------ chấm điểm tại một thời điểm
def features_at(panel: pd.DataFrame, when: pd.Timestamp) -> pd.DataFrame:
    """Đặc trưng tại dòng mới nhất của mỗi mã tới `when`; cùng công thức với ML._one nhưng tính một lần cho mọi mã."""
    past = panel[panel["t"] <= when]
    past = past[past.groupby("symbol")["t"].transform("size") >= ML.MIN_OBS_PER_DAY]
    cur = FR.rows_at(past, when).set_index("symbol")
    if cur.empty:
        return cur.reset_index()
    h = past[past["symbol"].isin(cur.index)].copy()
    h["depth"] = h["depth_vnd"].clip(lower=1.0)
    age = h["symbol"].map(cur["t"]) - h["t"]
    w15 = h[age < pd.Timedelta(minutes=15)].groupby("symbol")
    w5 = h[age < pd.Timedelta(minutes=5)].groupby("symbol")
    cur["log_depth"] = np.log(cur["depth_vnd"].clip(lower=1.0))
    cur["imb_abs"] = cur["imbalance"].abs()
    cur["spread_ma15"] = w15["spread_bps"].mean()
    cur["spread_rel"] = cur["spread_bps"] / h.groupby("symbol")["spread_bps"].median()
    cur["depth_rel"] = cur["log_depth"] - np.log(w15["depth"].mean())
    cur["imb_chg"] = cur["imbalance"] - w5["imbalance"].mean()
    cur["tod"] = (cur["t"] - cur["t"].dt.normalize()).dt.total_seconds() / 60.0 - 9 * 60
    cur["is_hnx"] = (cur["exchange"] == "HNX").astype(float)
    cur["is_upcom"] = (cur["exchange"] == "UPCOM").astype(float)
    return cur.reset_index()


def score(panel: pd.DataFrame, when: pd.Timestamp, model: dict) -> pd.DataFrame:
    """Điểm nguy cơ của mọi mã đủ điều kiện, chỉ dùng dữ liệu tới `when`."""
    cur = features_at(panel, when)
    if cur.empty:
        return cur
    cur = ML.label(cur.assign(fut_exists=False, fut_spread=np.nan, fut_log_depth=np.nan), _thresholds(model))
    cur["Logistic"] = probability(cur, model)
    return cur


def _thresholds(model: dict) -> pd.DataFrame:
    return pd.DataFrame.from_dict(model["thresholds"], orient="index", columns=["thr_spread", "thr_depth"])


def valid_time(last: pd.Timestamp, exchange: str) -> pd.Timestamp | None:
    """Phút gần nhất mà cả lúc dự báo và 15 phút sau đều trong giờ khớp lệnh liên tục (mô hình chỉ học các lúc này)."""
    t = last
    while t >= last.normalize() + pd.Timedelta(hours=9):
        later = t + pd.Timedelta(minutes=ML.HORIZON_MIN)
        if all(session_from_clock(x.time(), exchange) == "LO" for x in (t, later)):
            return t
        t -= pd.Timedelta(minutes=1)
    return None


def _top(scored: pd.DataFrame, exchange: str) -> tuple[int, dict]:
    part = scored[scored["exchange"] == exchange] if not scored.empty else scored
    if len(part) < FR.MIN_CANDIDATES:
        return len(part), {}
    return len(part), {
        m: [{"symbol": r.symbol, "t": r.t, "score": float(getattr(r, col)), "now_dry": bool(r.base_score > 1), "y": None}
            for r in part.sort_values([col, "symbol"], ascending=[False, True]).head(ML.TOP_K).itertuples()]
        for m, col in METHODS.items()}


def _add_outcomes(panel: pd.DataFrame, top: dict, model: dict) -> None:
    """Điền kết quả thật cho các mã đã chọn trước đó, cùng quy tắc nhãn với lúc đánh giá."""
    picks = {r["symbol"] for rows in top.values() for r in rows}
    if not picks:
        return
    full = pd.concat([ML._one(g) for _, g in panel[panel["symbol"].isin(picks)].groupby("symbol")], ignore_index=True)
    y = ML.label(full, _thresholds(model)).set_index(["symbol", "t"])["y"]
    for rows in top.values():
        for r in rows:
            v = y.get((r["symbol"], r["t"]), np.nan)
            r["y"] = None if pd.isna(v) else int(v)


def forecast(panel: pd.DataFrame, model: dict) -> dict:
    """Dự báo mới nhất mỗi sàn, kèm lần dự báo gần nhất đã đủ thời gian để đối chiếu kết quả thật."""
    last = panel["t"].max()
    cache: dict = {}

    def scored(when: pd.Timestamp) -> pd.DataFrame:
        if when not in cache:
            cache[when] = score(panel, when, model)
        return cache[when]

    out: dict = {"last": last, "exchanges": {}}
    for ex in FR.EXCHANGES:
        cell: dict = {"when": valid_time(last, ex), "n": 0, "top": {}, "check_when": None, "check": {}}
        if cell["when"] is not None:
            cell["n"], cell["top"] = _top(scored(cell["when"]), ex)
        # chờ 15 phút + dung sai 3 phút thì kết quả thật mới không thay đổi nữa
        cell["check_when"] = valid_time(last - pd.Timedelta(minutes=ML.HORIZON_MIN + ML.TOLERANCE_MIN), ex)
        if cell["check_when"] is not None:
            _, cell["check"] = _top(scored(cell["check_when"]), ex)
            _add_outcomes(panel, cell["check"], model)
        out["exchanges"][ex] = cell
    return out


def live_day(model: dict, base: Path = D.DATA_DIR) -> str | None:
    """Phiên mới nhất nằm SAU mọi phiên đã học; không bao giờ chấm điểm lại phiên đã dùng để học."""
    days = [d for d in D.available_days(base) if d > max(model["train_days"])
            and any((base / d / n).exists() for n in FILES)]
    return days[0] if days else None


def is_current(when: datetime, now: datetime) -> bool:
    """Dự báo có còn hướng tới tương lai không: chỉ khi giờ hiện tại cách lúc dự báo không quá 3 phút."""
    return 0 <= (now - when).total_seconds() <= 180


def main() -> None:
    result = FR.load()
    if result is None:
        print("Chưa có results/forecast.json; hãy chạy forecast_replay trước.")
        return
    days = result["evaluation"]["days"]  # học đúng các phiên đã dùng trong báo cáo, không lấy phiên đang ghi
    model = fit(ML.build_dataset(ML.load_panel(days)))
    FR.save(model, MODEL_PATH)
    print(f"Đã lưu {MODEL_PATH.relative_to(ROOT)} ({MODEL_PATH.stat().st_size / 1e3:.0f} KB): {len(days)} phiên "
          f"{days[0]} -> {days[-1]}, {model['n_train']:,} dòng, {len(model['thresholds']):,} mã có ngưỡng")


if __name__ == "__main__":
    main()
