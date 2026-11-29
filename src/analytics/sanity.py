"""Kiểm tra logic tài chính trên dữ liệu thật — chạy được với BẤT KỲ lượng dữ liệu nào (kể cả 1 ảnh chụp)."""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.common import ROOT
from src.data.parse import build_book
from src.finance.liquidity import add_book_metrics, book_levels, simulate_market_order

NOTIONALS = [100e6, 1e9, 5e9]  # 100 triệu, 1 tỷ, 5 tỷ đồng


def load_any(day_dir: Path) -> tuple[pd.DataFrame, str]:
    """Ảnh sổ lệnh của một ngày: ảnh toàn thị trường mới nhất (latest_market.json) hoặc ảnh lúc đóng cửa (eod.json)."""
    for name, label in (("latest_market.json", "ảnh toàn thị trường mới nhất"), ("eod.json", "ảnh cuối ngày (eod.json)")):
        p = day_dir / name
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        ts = datetime.fromisoformat(data.get("recv_ts") or data["saved_at"])
        rows = data.get("rows") or data.get("stocks") or []
        df = build_book((ts, r) for r in rows if isinstance(r, dict) and r.get("symbol"))
        if not df.empty:
            return df, label
    return pd.DataFrame(), "không có"


def latest_per_symbol(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values("recv_ts").groupby("symbol").tail(1).set_index("symbol").sort_index()


def check(name: str, ok: bool, detail: str) -> bool:
    print(f"  [{'ĐẠT' if ok else 'KHÔNG ĐẠT'}] {name}" + (f" -> {detail}" if detail else ""))
    return ok


def invariant_results(m: pd.DataFrame) -> list[tuple[str, bool, str]]:
    """Các bất biến tài chính (luôn phải đúng nếu dữ liệu và công thức đúng). Trả về (tên, đạt?, chi tiết)."""
    out: list[tuple[str, bool, str]] = []
    two = m[m["mid"] > 0]

    def check(name: str, ok: bool, detail: str) -> int:  # cùng chữ ký với hàm in, để giữ nguyên thân hàm bên dưới
        out.append((name, bool(ok), detail))
        return 0

    fails = 0
    # 1. sổ lệnh 2 phía: giá mua tốt nhất < giá bán tốt nhất (nếu không là sổ lệnh chéo, chỉ hợp lệ lúc ATO/ATC)
    crossed = two[two["bidPrice1"] >= two["askPrice1"]].index.tolist()
    fails += not check("bid1 < ask1 ở sổ lệnh 2 phía", not crossed, f"sổ lệnh chéo: {crossed}" if crossed else "")
    # 2. spread phải là bội số nguyên của bước giá HOSE, tối thiểu 1 bước
    bad_tick = two[(two["spread_ticks"] < 1 - 1e-9) | ((two["spread_ticks"] - two["spread_ticks"].round()).abs() > 1e-6)]
    fails += not check("spread = số nguyên lần bước giá, >= 1 bước", bad_tick.empty,
                       ", ".join(f"{s}:{v:.2f} bước" for s, v in bad_tick["spread_ticks"].items()))
    # 3. giá các mức phải đơn điệu: bid1 > bid2 > bid3 ; ask1 < ask2 < ask3
    def mono(r, side):
        p = [r[f"{side}Price{i}"] for i in (1, 2, 3) if r[f"{side}Price{i}"] > 0]
        return all(a > b for a, b in zip(p, p[1:])) if side == "bid" else all(a < b for a, b in zip(p, p[1:]))
    bad_mono = [s for s, r in m.iterrows() if not (mono(r, "bid") and mono(r, "ask"))]
    fails += not check("giá mua giảm dần, giá bán tăng dần theo mức", not bad_mono, str(bad_mono) if bad_mono else "")
    # 4. giá nằm trong biên độ trần/sàn
    out_of_band = [s for s, r in m.iterrows() for side in ("bid", "ask") for i in (1, 2, 3)
                   if r[f"{side}Price{i}"] > 0 and r["floorPrice"] > 0
                   and not (r["floorPrice"] <= r[f"{side}Price{i}"] <= r["ceilingPrice"])]
    fails += not check("mọi mức giá nằm trong [sàn, trần]", not out_of_band,
                       str(sorted(set(out_of_band))) if out_of_band else "")
    # 5. mất cân bằng trong [-1, 1]
    imb = two["imbalance"].dropna()
    fails += not check("mất cân bằng nằm trong [-1, 1]", imb.between(-1, 1).all(), "")
    # 6. chi phí trượt giá không giảm khi lệnh lớn hơn (ăn sâu hơn vào sổ lệnh)
    bad_mono_cost = []
    for s, r in two.iterrows():
        costs = [simulate_market_order(book_levels(r, "bid"), q, r["mid"]).cost_bps for q in NOTIONALS]
        costs = [c for c in costs if not math.isnan(c)]
        if any(b < a - 1e-9 for a, b in zip(costs, costs[1:])):
            bad_mono_cost.append(s)
    fails += not check("chi phí trượt giá tăng (không giảm) theo quy mô lệnh", not bad_mono_cost,
                       str(bad_mono_cost) if bad_mono_cost else "")
    # 7. chi phí tối thiểu = nửa spread (khớp ngay ở mức 1)
    half = []
    for s, r in two.iterrows():
        c = simulate_market_order(book_levels(r, "bid"), 100e6, r["mid"]).cost_bps
        if not math.isnan(c) and c < r["spread_bps"] / 2 - 1e-6:
            half.append(s)
    fails += not check("chi phí bán >= nửa spread", not half, str(half) if half else "")
    return out


def run_checks(m: pd.DataFrame) -> int:
    print("\n2) SOÁT BẤT BIẾN TÀI CHÍNH")
    results = invariant_results(m)
    for name, ok, detail in results:
        check(name, ok, detail)
    return sum(not ok for _, ok, _ in results)


def main() -> None:
    ap = argparse.ArgumentParser(description="Kiểm tra logic tài chính trên dữ liệu thật")
    ap.add_argument("--day", help="YYYY-MM-DD (mặc định: ngày mới nhất trong data_raw)")
    args = ap.parse_args()

    base = ROOT / "data_raw"
    days = sorted(p.name for p in base.iterdir() if p.is_dir()) if base.exists() else []
    if not days:
        print("Chưa có dữ liệu trong data_raw. Chạy bộ ghi:  python -m src.ssi_api.stream --until 15:05")
        return
    day = args.day or days[-1]
    df, src = load_any(base / day)
    if df.empty:
        print(f"Ngày {day} không có dữ liệu đọc được.")
        return
    m = add_book_metrics(latest_per_symbol(df).reset_index()).set_index("symbol")
    for q in NOTIONALS:
        cells = []
        for _, r in m.iterrows():
            if not r["mid"] > 0:
                cells.append("-")
                continue
            f = simulate_market_order(book_levels(r, "bid"), q, r["mid"])
            # '*' = 3 mức giá KHÔNG đủ hấp thụ cả lệnh -> con số chỉ là cận dưới của chi phí thật
            cells.append("-" if math.isnan(f.cost_bps) else f"{f.cost_bps:,.1f}" + ("" if f.fully_filled else "*"))
        m[f"bán {q / 1e9:g} tỷ (bps)"] = cells
    print(f"Ngày {day} | nguồn: {src} | {len(df):,} dòng, {m.shape[0]} mã | ảnh mới nhất lúc "
          f"{pd.to_datetime(df['recv_ts']).max():%H:%M:%S}")
    print("\n1) CHỈ SỐ ẢNH MỚI NHẤT (sắp xếp theo spread)")
    cols = ["bidPrice1", "askPrice1", "spread_ticks", "spread_bps", "depth_bid_vnd", "depth_ask_vnd", "imbalance"] + \
           [c for c in m.columns if c.startswith("bán ")]
    view = m[cols].sort_values("spread_bps").copy()
    view["depth_bid_vnd"] = (view["depth_bid_vnd"] / 1e9).round(2)
    view["depth_ask_vnd"] = (view["depth_ask_vnd"] / 1e9).round(2)
    view = view.rename(columns={"depth_bid_vnd": "sâu mua (tỷ)", "depth_ask_vnd": "sâu bán (tỷ)"})
    with pd.option_context("display.width", 200, "display.max_columns", 20, "display.float_format", "{:,.2f}".format):
        print(view.to_string())
    print("   * = 3 mức giá không đủ hấp thụ cả lệnh: chi phí thật CAO HƠN con số này (cận dưới).")
    if "C" in set(df["session"]) or "PT" in set(df["session"]):
        print("   (Lưu ý: ảnh chụp ngoài giờ khớp lệnh liên tục -> sổ lệnh có thể là trạng thái sau ATC.)")

    fails = run_checks(m)
    print(f"\nKẾT QUẢ: {'mọi bất biến đều ĐẠT' if fails == 0 else f'{fails} bất biến KHÔNG ĐẠT, gửi kết quả này để kiểm tra'}")


if __name__ == "__main__":
    main()
