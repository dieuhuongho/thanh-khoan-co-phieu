"""Tính sẵn kết quả dự báo và phần xem lại theo ngày, lưu vào results/forecast.json cho dashboard đọc."""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.analytics import liquidity_ml as ML
from src.common import ROOT, now_vn

RESULT_PATH = ROOT / "results" / "forecast.json"
VERSION = 1  # tăng khi đổi cấu trúc file để dashboard không đọc nhầm bản cũ
TIMES = ("10:00", "11:00", "13:30", "14:00")  # chọn trước, giống nhau cho mọi ngày, không chọn theo kết quả
EXCHANGES = ("HOSE", "HNX", "UPCOM")
METHODS = {"Logistic": "Logistic", "GradientBoosting": "GradientBoosting", "Baseline": "base_score"}
LOOKBACK_MIN = 2  # dùng dòng mới nhất của mỗi mã trong 2 phút tới thời điểm dự báo
MIN_CANDIDATES = 2 * ML.TOP_K  # cùng quy tắc với Precision@5: ít hơn 10 mã thì không xếp hạng

DAY_NOTES = {
    "2026-11-17": "Chỉ học từ 1 ngày (16/11, ghi từ 10:31) nên kết quả kém tin cậy.",
    "2026-11-18": "Bộ ghi gián đoạn 10:16–10:19.",
    "2026-11-19": "UPCOM chỉ ghi được 90 mã.",
    "2026-11-23": "Không có dữ liệu HPG.",
    "2026-11-26": "Bộ ghi bắt đầu lúc 9:49.",
    "2026-11-27": "Trước 9:42 chỉ nhận dưới 50 mã; từ 9:42 đăng ký dữ liệu theo sàn.",
}


def rows_at(rows: pd.DataFrame, when: pd.Timestamp) -> pd.DataFrame:
    """Dòng mới nhất của mỗi mã trong khoảng 2 phút tới `when`; không dùng dòng nào sau `when`."""
    cur = rows[(rows["t"] <= when) & (rows["t"] >= when - pd.Timedelta(minutes=LOOKBACK_MIN))]
    return cur.sort_values(["t", "symbol"]).groupby("symbol").tail(1)


def replay_day(train_days: list[str], test_day: str, rows: pd.DataFrame, models: dict) -> dict:
    """5 mã nguy cơ cao nhất mỗi sàn tại các giờ cố định của một ngày, kèm kết quả thật khoảng 15 phút sau."""
    out: dict = {"train_days": list(train_days), "note": DAY_NOTES.get(test_day, ""), "times": {}}
    for hhmm in TIMES:
        cur = rows_at(rows, pd.Timestamp(f"{test_day} {hhmm}", tz=rows["t"].dt.tz)).copy()
        for name, model in models.items():
            cur[name] = model.predict_proba(cur[ML.FEATURES])[:, 1] if len(cur) else np.nan
        cells: dict = {}
        for ex in EXCHANGES:
            part = cur[cur["exchange"] == ex]
            known = part["y"].dropna()
            cell: dict = {"n": int(len(part)), "n_known": int(len(known)),
                          "dry_rate": float(known.mean()) if len(known) else None, "top": {}}
            if len(part) >= MIN_CANDIDATES:
                for method, col in METHODS.items():
                    # điểm bằng nhau thì xếp theo tên mã để kết quả luôn giống nhau mỗi lần chạy
                    best = part.sort_values([col, "symbol"], ascending=[False, True]).head(ML.TOP_K)
                    cell["top"][method] = [
                        {"symbol": r.symbol, "t": r.t.strftime("%H:%M"), "score": float(getattr(r, col)),
                         "spread_bps": float(r.spread_bps), "depth_vnd": float(r.depth_vnd),
                         # base_score > 1 nghĩa là NGAY LÚC DỰ BÁO spread đã vượt P90 hoặc độ sâu đã dưới P10
                         "now_dry": bool(r.base_score > 1), "y": None if pd.isna(r.y) else int(r.y)} for r in best.itertuples()]
            cells[ex] = cell
        out["times"][hhmm] = cells
    return out


def hits(top: list[dict]) -> tuple[int, int]:
    """(số mã đúng, số mã đã biết kết quả) trong một danh sách."""
    known = [r["y"] for r in top if r["y"] is not None]
    return sum(known), len(known)


def totals(replay: dict) -> dict:
    """Cộng kết quả của MỌI ngày, giờ, sàn để không ai chỉ nhìn vào những lần dự báo đẹp."""
    out = {m: {"right": 0, "known": 0, "lists": 0, "picks": 0, "already_dry": 0} for m in METHODS}
    for day in replay.values():
        for cells in day["times"].values():
            for cell in cells.values():
                for m, top in cell["top"].items():
                    right, known = hits(top)
                    out[m]["right"] += right
                    out[m]["known"] += known
                    out[m]["lists"] += 1
                    out[m]["picks"] += len(top)
                    out[m]["already_dry"] += sum(r["now_dry"] for r in top)
    return out


def clean(x):
    """Đổi NaN/vô cực thành None và kiểu numpy thành kiểu Python để ghi được JSON chuẩn."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def build(ds: pd.DataFrame) -> dict:
    """Đánh giá walk-forward, hệ số logistic và phần xem lại theo ngày."""
    replay: dict = {}

    def keep(train_days, test_day, rows, models) -> None:
        replay[test_day] = replay_day(train_days, test_day, rows, models)

    res = ML.walk_forward(ds, on_fold=keep)
    try:
        coefs = ML.logistic_coefficients(ds).to_dict()
    except ValueError:
        coefs = {}
    return clean({"version": VERSION, "generated_at": now_vn().isoformat(timespec="seconds"), "n_rows": len(ds),
                  "horizon_min": ML.HORIZON_MIN, "times": TIMES, "evaluation": res, "coefficients": coefs,
                  "replay": replay, "replay_totals": totals(replay)})


def save(result: dict, path: Path = RESULT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)


def load(path: Path = RESULT_PATH) -> dict | None:
    """Đọc kết quả tính sẵn; None nếu chưa có, file hỏng hoặc khác phiên bản."""
    try:
        r = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return r if isinstance(r, dict) and r.get("version") == VERSION else None


def training_allowed() -> bool:
    """Có hiện nút huấn luyện không: mặc định chỉ trên Windows, vì huấn luyện tốn khoảng 3 GB RAM."""
    flag = os.environ.get("NA01_ALLOW_TRAIN", "").strip()
    return flag == "1" if flag else sys.platform == "win32"  # máy chủ Linux (VPS, Streamlit Cloud): ẩn nút


def main() -> None:
    panel = ML.load_panel()
    if panel.empty:
        print("Chưa có dữ liệu sổ lệnh trong phiên trong data_raw.")
        return
    ds = ML.build_dataset(panel)
    result = build(ds) if not ds.empty else None
    if result is None or result["evaluation"]["status"] != "ok":
        print("Chưa đủ dữ liệu có nhãn để đánh giá; không ghi file kết quả.")
        return
    save(result)
    print(f"Đã lưu {RESULT_PATH.relative_to(ROOT)} ({RESULT_PATH.stat().st_size / 1e3:.0f} KB), "
          f"{len(result['replay'])} ngày xem lại")
    for m, v in result["replay_totals"].items():
        print(f"  {m:17s} đúng {v['right']}/{v['known']} trong {v['lists']} danh sách; "
              f"đã khô sẵn lúc dự báo {v['already_dry']}/{v['picks']}")


if __name__ == "__main__":
    main()
