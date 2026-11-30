"""Thanh khoản cổ phiếu (HOSE · HNX · UPCOM) — dashboard."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # cho phép `streamlit run src/app/dashboard.py` từ thư mục dự án
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src.analytics import forecast_live as FL  # noqa: E402
from src.analytics import forecast_replay as FR  # noqa: E402
from src.app import data as D  # noqa: E402
from src.app import theme as T  # noqa: E402

NOTIONALS = {"100 triệu": 100e6, "500 triệu": 500e6, "1 tỷ": 1e9, "5 tỷ": 5e9, "10 tỷ": 10e9}
PLOT_CFG = {"displayModeBar": False, "responsive": True}
TOP = 20

st.set_page_config(page_title="Thanh khoản cổ phiếu", page_icon="◎", layout="wide", initial_sidebar_state="collapsed")
_mode = getattr(getattr(st.context, "theme", None), "type", None)  # 'light' | 'dark' theo giao diện đang bật
T.apply(_mode if _mode in ("light", "dark") else "dark")  # tối = "Cinnabar", sáng = bảng màu tài chính sáng
st.markdown(T.css(), unsafe_allow_html=True)
from src.app.background import inject_globe, set_theme  # noqa: E402

set_theme()  # lần đầu mở: mặc định giao diện tối "Cinnabar"; sau đó giữ lựa chọn của người xem
inject_globe(T.MODE)  # nền địa cầu động (src/app/background.py): đỏ son khi tối, xanh dương khi sáng


# ---------------------------------------------------------------- định dạng
def vn(x: float, nd: int = 0) -> str:
    """Định dạng số kiểu Việt Nam: 1.234.567,8"""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    s = f"{x:,.{nd}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def money(vnd: float) -> str:
    if vnd is None or np.isnan(vnd):
        return "–"
    if abs(vnd) >= 1e12:
        return f"{vn(vnd / 1e12, 2)} nghìn tỷ"
    if abs(vnd) >= 1e9:
        return f"{vn(vnd / 1e9, 2)} tỷ"
    if abs(vnd) >= 1e6:
        return f"{vn(vnd / 1e6, 2)} triệu"
    return f"{vn(vnd)} đ"


def html(s: str) -> None:
    st.markdown(s, unsafe_allow_html=True)


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


# ---------------------------------------------------------------- dữ liệu (có cache)
@st.cache_data(show_spinner=False)
def _load(day: str, stamp: float) -> tuple[pd.DataFrame, str]:
    return D.load(day)


def _stamp(day: str) -> float:
    folder = D.DATA_DIR / day
    return max((p.stat().st_mtime for p in folder.glob("*") if p.is_file()), default=0.0)


@st.cache_data(show_spinner=False)
def _intraday(day: str, bucket: int) -> pd.DataFrame:
    """bucket = mốc 5 phút: dữ liệu trong phiên chỉ tính lại tối đa 5 phút/lần (file toàn thị trường rất lớn)."""
    return D.intraday_day(day)


@st.cache_data(show_spinner=False)
def _vn30(day: str, stamp: float) -> list[str]:
    return D.vn30_list(day)


@st.cache_data(show_spinner=False)
def _forecast(mtime: float) -> dict | None:
    """Đọc kết quả dự báo tính sẵn (file nhỏ); mtime để đọc lại khi file đổi."""
    return FR.load()


@st.cache_data(show_spinner=False)
def _live_model(mtime: float) -> dict | None:
    """Đọc mô hình đã học từ các phiên trước; mtime để đọc lại khi file đổi."""
    return FL.load()


@st.cache_resource(show_spinner=False, max_entries=1)
def _live_panel(day: str) -> FL.LivePanel:
    """Bộ đọc dần dùng chung cho mọi người xem: mỗi lần chỉ đọc phần dữ liệu mới ghi."""
    return FL.LivePanel(day)


METHOD_LABEL = {"Logistic": "Logistic (chính)", "GradientBoosting": "Gradient Boosting", "Baseline": "Baseline"}
EVAL_METHODS = {"Baseline (kém hiện tại)": "Baseline", "Logistic": "Logistic", "GradientBoosting": "Gradient Boosting"}
COEF_NAMES = {"spread_ma15": "Spread TB 15 phút", "spread_bps": "Spread hiện tại", "log_depth": "Độ sâu (log)",
              "is_upcom": "Sàn UPCOM", "tod": "Giờ trong phiên", "is_hnx": "Sàn HNX",
              "depth_rel": "Độ sâu so với 15 phút trước", "spread_rel": "Spread so với bình thường của mã",
              "imbalance": "Mất cân bằng", "imb_abs": "|Mất cân bằng|", "imb_chg": "Đổi mất cân bằng 5 phút",
              "spr_thr": "Spread so với ngưỡng P90 của mã", "dep_thr": "Độ sâu so với ngưỡng P10 của mã"}


def pct(x: float | None, nd: int = 1) -> str:
    return "–" if x is None else f"{vn(x * 100, nd)}%"


def num(x: float | None, nd: int) -> str:
    return "–" if x is None else vn(x, nd)


def dmy(day: str, fmt: str = "%d/%m/%Y") -> str:
    return pd.Timestamp(day).strftime(fmt)


def simple_table(head: list[str], rows: list[list[str]], n_text: int = 1) -> str:
    """Bảng HTML: n_text cột đầu căn trái, các cột số căn phải."""
    cls = [' class="t"' if i < n_text else "" for i in range(len(head))]
    th = "".join(f"<th{c}>{h}</th>" for c, h in zip(cls, head))
    body = "".join("<tr>" + "".join(f"<td{c}>{v}</td>" for c, v in zip(cls, r)) + "</tr>" for r in rows)
    return f'<table class="rank fc"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def hit_text(top: list[dict] | None) -> str:
    """'4/5'; có mã chưa biết kết quả thì ghi rõ; sàn quá ít mã thì '–'."""
    if not top:
        return "–"
    right, known = FR.hits(top)
    return f"{right}/{known}" + (f" ({len(top) - known} chưa rõ)" if known < len(top) else "")


def outcome_html(y: int | None) -> str:
    if y is None:
        return f'<span style="color:{T.MUTED}">Chưa rõ</span>'
    if y:
        return f'<span style="color:{T.UP};font-weight:700">Khô · đúng</span>'
    return f'<span style="color:{T.DOWN};font-weight:700">Không khô · sai</span>'


def render_live() -> None:
    """Dự báo từ sổ lệnh mới nhất bằng mô hình học sẵn, kèm đối chiếu lần dự báo trước đó."""
    html('<div class="sec"><b>Dự báo từ dữ liệu mới nhất</b><span>mô hình học từ các phiên trước · '
         'sổ lệnh của phiên mới</span></div>')
    model = _live_model(FL.MODEL_PATH.stat().st_mtime) if FL.MODEL_PATH.exists() else None
    if model is None:
        html('<div class="note fc">Chưa có mô hình học sẵn. Tạo bằng lệnh '
             '<code>python -m src.analytics.forecast_live</code>.</div>')
        return
    learned = model["train_days"]
    day = FL.live_day(model)
    panel = _live_panel(day).update() if day else pd.DataFrame()
    if panel.empty:
        html(f'<div class="note fc">Chưa có phiên nào sau {dmy(learned[-1])} để dự báo. Phần này hoạt động khi bộ ghi đang '
             'chạy trên máy mở dashboard; bên dưới là kết quả kiểm tra các phiên trước.</div>')
        return
    res = FL.forecast(panel, model)
    now = pd.Timestamp.now(tz=res["last"].tz)
    cells = res["exchanges"]
    current = any(c["top"] and FL.is_current(c["when"], now) for c in cells.values())
    state = (f'<b style="color:{T.UP}">● Đang dự báo theo dữ liệu mới</b>' if current else
             f'<b style="color:{T.WARN}">● Không phải dự báo cho hiện tại</b> (ngoài giờ dự báo được, chưa đủ 20 phút dữ '
             'liệu hoặc bộ ghi đã dừng)')
    html(f'<div class="note fc">{state}. Dữ liệu phiên <b>{dmy(day)}</b>, phút hoàn chỉnh gần nhất '
         f'<b>{res["last"]:%H:%M}</b>; dashboard tính lúc {now:%H:%M:%S %d/%m}. Mô hình và ngưỡng học từ {len(learned)} phiên '
         f'({dmy(learned[0], "%d/%m")} đến {dmy(learned[-1], "%d/%m")}) và <b>không học từ phiên này</b>. Bật "Tự cập nhật 30 '
         'giây" ở đầu trang để danh sách đổi theo dữ liệu mới. Phần này không đổi theo bộ lọc ngày và sàn.</div>')
    method = st.segmented_control("Cách dự báo mới nhất", list(FL.METHODS), default="Logistic", key="fl_method",
                                  format_func=METHOD_LABEL.get) or "Logistic"
    horizon = pd.Timedelta(minutes=model["horizon_min"])
    for col, ex in zip(st.columns(len(FR.EXCHANGES), gap="medium"), FR.EXCHANGES):
        cell = cells[ex]
        with col:
            top = cell["top"].get(method)
            span = f'{cell["when"]:%H:%M} → khoảng {cell["when"] + horizon:%H:%M}' if cell["when"] is not None else "–"
            html(f'<div class="sec"><b>{ex} · 5 mã nguy cơ cao nhất</b><span>{span}</span></div>')
            if not top:
                html(f'<div class="note fc">Có {cell["n"]} mã đủ điều kiện (cần ít nhất {FR.MIN_CANDIDATES} mã, mỗi mã có từ '
                     '20 phút dữ liệu) nên chưa xếp hạng.</div>')
            else:
                html(simple_table(["#", "Mã", "Giờ", "Hiện tại", "Điểm"],
                                  [[str(i), f'<b>{r["symbol"]}</b>', f'{r["t"]:%H:%M}',
                                    "Đã khô" if r["now_dry"] else "Chưa khô", vn(r["score"], 2)]
                                   for i, r in enumerate(top, 1)], 2))
                html(f'<div class="note fc">Xếp từ {vn(cell["n"])} mã đủ điều kiện.</div>')
            old = cell["check"].get(method)
            if old:
                html(f'<div class="sec"><b>Đối chiếu dự báo lúc {cell["check_when"]:%H:%M}</b>'
                     f'<span>đúng {hit_text(old)}</span></div>')
                html(simple_table(["#", "Mã", "Lúc dự báo", "Thực tế"],
                                  [[str(i), f'<b>{r["symbol"]}</b>', "Đã khô" if r["now_dry"] else "Chưa khô",
                                    outcome_html(r["y"])] for i, r in enumerate(old, 1)], 2))
    html('<div class="note fc"><b>Đọc kết quả thế nào:</b> điểm chỉ dùng để xếp hạng trong cùng một cách dự báo; điểm '
         'Logistic chưa được kiểm tra như một xác suất. "Đã khô" nghĩa là mã đã vượt ngưỡng ngay lúc dự báo, nên dự báo chủ '
         'yếu cho biết mã có <b>tiếp tục khô</b> hay không. Phần đối chiếu dùng mô hình này chấm lại bằng dữ liệu tới đúng lúc '
         'đó; một lần đúng hay sai chỉ là ví dụ, kết luận phải dựa vào kết quả kiểm tra nhiều phiên bên dưới. Chỉ dự '
         'báo khi 15 phút sau vẫn trong giờ khớp lệnh liên tục.</div>')


def render_replay(fc: dict) -> None:
    """Xem lại dự báo: chọn ngày, giờ, cách dự báo; hiện 5 mã mỗi sàn và kết quả thật khoảng 15 phút sau."""
    replay = fc["replay"]
    days_r = sorted(replay, reverse=True)
    html('<div class="sec"><b>Xem lại dự báo theo ngày</b><span>xem lại quá khứ để kiểm chứng · '
         'không phải dự báo cho hôm nay</span></div>')
    c1, c2, c3 = st.columns([1, 1.5, 2], vertical_alignment="bottom")
    day = c1.selectbox("Ngày dự báo", days_r, format_func=dmy, key="fc_day")
    hhmm = c2.segmented_control("Giờ dự báo", fc["times"], default=fc["times"][0], key="fc_time") or fc["times"][0]
    method = c3.segmented_control("Cách dự báo", list(METHOD_LABEL), default="Logistic", key="fc_method",
                                  format_func=METHOD_LABEL.get) or "Logistic"
    info = replay[day]
    note = f' <b style="color:{T.WARN}">{info["note"]}</b>' if info["note"] else ""
    html(f'<div class="note fc">Mô hình và ngưỡng chỉ học từ: <b>{", ".join(dmy(d, "%d/%m") for d in info["train_days"])}</b>. '
         f'Kết quả thật lấy khoảng {fc["horizon_min"]} phút sau.{note}</div>')
    cells = info["times"][hhmm]
    for col, ex in zip(st.columns(len(FR.EXCHANGES), gap="medium"), FR.EXCHANGES):
        cell = cells[ex]
        top = cell["top"].get(method)
        with col:
            html(f'<div class="sec"><b>{ex} · 5 mã nguy cơ cao nhất</b><span>đúng {hit_text(top)}</span></div>')
            if not top:
                html(f'<div class="note fc">Chỉ có {cell["n"]} mã đủ điều kiện (cần ít nhất {FR.MIN_CANDIDATES}) nên không '
                     'xếp hạng.</div>')
                continue
            rows = []
            for i, r in enumerate(top, 1):
                rows.append([str(i), f'<b>{r["symbol"]}</b>', r["t"],
                             "Đã khô" if r["now_dry"] else "Chưa khô", outcome_html(r["y"])])
            html(simple_table(["#", "Mã", "Giờ", "Lúc dự báo", "Thực tế"], rows, 2))
            html(f'<div class="note fc">Xếp từ {vn(cell["n"])} mã đủ điều kiện. Trong {vn(cell["n_known"])} mã biết kết quả '
                 f'của sàn này, {pct(cell["dry_rate"])} khô thanh khoản.</div>')
    html(f'<div class="sec"><b>So sánh ba cách · {dmy(day)} {hhmm}</b><span>số mã đúng / số mã đã biết kết quả</span></div>')
    html(simple_table(["Cách dự báo", *FR.EXCHANGES],
                      [[METHOD_LABEL[m], *(hit_text(cells[ex]["top"].get(m)) for ex in FR.EXCHANGES)]
                       for m in METHOD_LABEL]))
    tot = fc["replay_totals"]
    parts = [f'{METHOD_LABEL[m]} {vn(tot[m]["right"])}/{vn(tot[m]["known"])}'
             + (f' ({pct(tot[m]["right"] / tot[m]["known"])})' if tot[m]["known"] else "") for m in METHOD_LABEL]
    dry = " · ".join(f'{METHOD_LABEL[m]} {pct(tot[m]["already_dry"] / tot[m]["picks"])}'
                     for m in METHOD_LABEL if tot[m]["picks"])
    html(f'<div class="note fc"><b>Đọc kết quả thế nào:</b> tỷ lệ mã được chọn vốn <b>đã khô ngay lúc dự báo</b> (spread '
         f'vượt P90 hoặc độ sâu dưới P10 của chính mã) là: {dry}. Với các mã này, "đúng" nghĩa là mã <b>vẫn khô</b>, '
         'không phải dự báo được một lần chuyển từ bình thường sang khô.</div>')
    html(f'<div class="note fc"><b>Cộng mọi ngày, giờ và sàn:</b> {" · ".join(parts)}. Các giờ '
         f'{", ".join(fc["times"])} được chọn trước và giống nhau cho mọi ngày. Một thời điểm chỉ là ví dụ; kết luận phải '
         'dựa vào bảng kết quả gộp ở trên. Chỉ xét mã có sổ lệnh hai phía, có ngưỡng học từ các ngày trước và có ít '
         'nhất 20 phút dữ liệu trong ngày.</div>')


def render_evaluation(fc: dict) -> None:
    """Bảng đánh giá ngoài mẫu: gộp, theo sàn, theo từng ngày kiểm tra, và hệ số logistic."""
    res = fc["evaluation"]
    if res["single_day"]:
        st.warning("Mới có 1 ngày dữ liệu: kết quả **chỉ để kiểm tra chương trình chạy được**, không dùng để kết luận.",
                   icon="⚠️")
    if res["status"] != "ok":
        html('<div class="empty"><b>Chưa đủ dữ liệu có nhãn để đánh giá</b></div>')
        return
    pooled = res["pooled"]
    a, b = st.columns(2, gap="large")
    with a:
        html(f'<div class="sec"><b>Kết quả gộp ngoài mẫu</b><span>{vn(pooled["n_test"])} dòng · '
             f'{pct(pooled["base_rate"])} khô · {len(res["folds"])} ngày kiểm tra</span></div>')
        html(simple_table(["Cách dự báo", "AUC-PR", "Precision@5", "Lift"],
                          [[lab, num(pooled[k]["auc_pr"], 3), pct(pooled[k]["p_at_5"]), num(pooled[k]["lift"], 2)]
                           for k, lab in EVAL_METHODS.items()]))
    with b:
        html('<div class="sec"><b>Precision@5 theo từng sàn</b><span>xếp hạng riêng trong mỗi sàn</span></div>')
        html(simple_table(["Sàn", "Số mã", "Tỷ lệ khô", *EVAL_METHODS.values()],
                          [[ex, vn(m["n_symbols"]), pct(m["base_rate"]), *(pct(m[k]["p_at_5"]) for k in EVAL_METHODS)]
                           for ex, m in res["by_exchange"].items()]))
    best = max(EVAL_METHODS, key=lambda k: pooled[k]["p_at_5"] if pooled[k]["p_at_5"] is not None else -1.0)
    verdict = ("Tính gộp, <b>chưa mô hình nào hơn baseline</b> về Precision@5." if best.startswith("Baseline") else
               f"Tính gộp, <b>{EVAL_METHODS[best]}</b> có Precision@5 cao nhất; cần xem thêm AUC-PR và từng ngày.")
    html(f'<div class="note fc">{verdict} Precision@5: mỗi phút lấy 5 mã có điểm cao nhất, bao nhiêu mã thật sự khô sau '
         f'{fc["horizon_min"]} phút. Lift = Precision@5 chia cho tỷ lệ khô chung.</div>')
    with st.expander("Kết quả từng ngày kiểm tra (AUC-PR / Precision@5)"):
        html(simple_table(["Ngày kiểm tra", "Số ngày đã học", *EVAL_METHODS.values()],
                          [[dmy(f["test_day"]), str(len(f["train_days"])),
                            *(f'{num(f["metrics"][k]["auc_pr"], 3)} / {pct(f["metrics"][k]["p_at_5"])}'
                              for k in EVAL_METHODS)] for f in res["folds"]]))


def render_coefficients(fc: dict) -> None:
    coefs = pd.Series(fc["coefficients"], dtype=float).dropna()
    if coefs.empty:
        return
    html('<div class="sec"><b>Yếu tố ảnh hưởng (hệ số logistic, đặc trưng đã chuẩn hóa)</b>'
         '<span>học trên toàn bộ dữ liệu, chỉ để giải thích · dương: tăng nguy cơ · âm: giảm nguy cơ</span></div>')
    fig = go.Figure(go.Bar(x=coefs.values, y=[COEF_NAMES.get(i, i) for i in coefs.index], orientation="h",
                           marker=dict(color=[T.DOWN if v > 0 else T.UP for v in coefs.values], cornerradius=3),
                           hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=11, color=T.TEXT))
    st.plotly_chart(T.plot_layout(fig, 24 * len(coefs) + 30), config=PLOT_CFG, width="stretch")


def train_button() -> None:
    """Nút huấn luyện lại, chỉ hiện ở nơi được phép; kết quả chỉ xem tạm, không ghi đè file dùng trong báo cáo."""
    if not FR.training_allowed():
        return
    with st.expander("Tính lại dự báo trên máy này"):
        html('<div class="note fc">Với 9 phiên cần khoảng 3 GB RAM và vài phút. Kết quả mới chỉ hiện trong cửa sổ này. Muốn '
             'lưu lại, chạy <code>python -m src.analytics.forecast_replay</code>.</div>')
        if not st.button("Chạy dự báo trên dữ liệu đã ghi", key="run_ml"):
            return
        from src.analytics import liquidity_ml as ML

        with st.spinner("Đang đọc dữ liệu và huấn luyện, vui lòng chờ vài phút..."):
            ds = ML.build_dataset(ML.load_panel())
            new = FR.build(ds) if not ds.empty else None
        if new is None:
            st.warning("Chưa có đủ sổ lệnh trong giờ giao dịch để tính.")
            return
        st.session_state["fc_new"] = new
        st.rerun()


def render_forecast() -> None:
    """Tab Dự báo: dự báo từ dữ liệu mới nhất, rồi kết quả kiểm tra tính sẵn; không huấn luyện khi mở trang."""
    html('<div class="sec first"><b>Dự báo khô thanh khoản · 15 phút tới</b>'
         '<span>đánh giá walk-forward theo ngày · không dự báo giá</span></div>')
    html('<div class="note fc">Một mã được coi là <b>khô thanh khoản</b> sau 15 phút nếu spread vượt P90, hoặc độ sâu dưới '
         'P10 của <b>chính mã đó</b>, hoặc sổ lệnh chỉ còn một phía. Chỉ xét mã đang có sổ lệnh <b>hai phía</b>. Khi đánh '
         'giá và xem lại, ngưỡng và mô hình chỉ học từ các ngày trước đó. Baseline: <i>"mã đang kém nhất so với ngưỡng '
         'của nó thì 15 phút sau vẫn kém"</i>. Công cụ học thuật, không phải khuyến nghị đầu tư.</div>')
    render_live()
    html('<div class="sec"><b>Kiểm tra mô hình trên các phiên trước</b><span>để biết dự báo đáng tin đến đâu</span></div>')
    fresh = st.session_state.get("fc_new")
    fc = fresh or (_forecast(FR.RESULT_PATH.stat().st_mtime) if FR.RESULT_PATH.exists() else None)
    if fc is None:
        html('<div class="empty"><b>Chưa có kết quả dự báo tính sẵn</b><br><br>Tạo bằng lệnh '
             '<code>python -m src.analytics.forecast_replay</code> trên máy có đủ dữ liệu.</div>')
        train_button()
        return
    used = fc["evaluation"]["days"]
    html(f'<div class="note fc"><b>{"Vừa tính, chưa lưu" if fresh else "Kết quả tính sẵn"}</b> lúc '
         f'{pd.Timestamp(fc["generated_at"]):%H:%M %d/%m/%Y} trên {len(used)} phiên ({dmy(used[0])} đến {dmy(used[-1])}, '
         f'{vn(fc["n_rows"])} dòng). Phần này không đổi theo bộ lọc ngày và sàn ở đầu trang.</div>')
    render_evaluation(fc)
    if fc["replay"]:
        render_replay(fc)
    render_coefficients(fc)
    train_button()


# ---------------------------------------------------------------- các mảnh giao diện
def header(label: str, color: str, live: bool, when: str, source: str, off_hours: bool) -> str:
    hint = ('<span class="hint" title="Ảnh chụp ngoài giờ khớp lệnh liên tục (sau ATC hoặc trước phiên): sổ lệnh là '
            'phần lệnh còn lại, chỉ dùng để xem cách tính, không dùng để kết luận về thanh khoản.">'
            'ⓘ ngoài giờ khớp lệnh</span> · ') if off_hours else ""
    return (
        '<div class="hdr"><div><div class="eyebrow"><i></i>HOSE · HNX · UPCOM · nguồn SSI FastConnect</div>'
        '<div class="name">Thanh khoản <em class="hl">cổ phiếu</em></div>'
        '<div class="sub">Chi phí thoát hàng tính từ sổ lệnh 3 mức giá</div>'
        '<div class="goal"><div><b>Mục tiêu:</b> cho biết mua/bán ngay X đồng một cổ phiếu sẽ <em class="hl">mất bao '
        'nhiêu</em> vì thanh khoản, mã nào <em class="hl">khó thoát hàng</em> và đang có dấu hiệu <em class="hl">khô '
        'thanh khoản</em>.</div><div><b>Dành cho:</b> nhà đầu tư cá nhân, người quản lý danh mục và bộ phận quản lý rủi '
        'ro. Công cụ học thuật, không phải khuyến nghị đầu tư.</div></div></div>'
        f'<div class="right"><div class="upd"><span class="dot{" live" if live else ""}" style="background:{color}">'
        f'</span>Cập nhật {when}</div>'
        f'<div class="sub">{hint}{label} · {source}</div></div></div>')


def seg_bar(parts: list[tuple[float, str]]) -> str:
    total = max(sum(n for n, _ in parts), 1)
    return '<div class="tbar">' + "".join(
        f'<i style="width:{n / total * 100:.2f}%;background:{c}"></i>' for n, c in parts) + '</div>'


def ind_row(label: str, value: str, extra: str = "") -> str:
    return f'<div class="ind"><span class="l">{label}</span><span class="v">{value}</span></div>{extra}'


def indicators(view: pd.DataFrame, universe: str, notional: float, amount_label: str, verb: str) -> str:
    """5 chỉ số tổng hợp: nhãn căn trái, số liệu căn phải, kèm 2 thanh tỷ trọng mảnh."""
    b = D.breadth(view)
    measurable = view[view["cost_bps"].notna()]
    med_cost = measurable["cost_bps"].median()
    thin = int((~measurable["full"]).sum())
    counts = view["tier"].value_counts()
    locked = int(view["cost_bps"].isna().sum())
    worst = measurable.sort_values(["full", "cost_bps"], ascending=[True, False]).head(1)
    worst_txt = (f'Khó thoát hàng nhất: <b>{worst.index[0]}</b> · {vn(worst.iloc[0]["cost_bps"], 1)} bps'
                 f'{" · không đủ chỗ" if not worst.iloc[0]["full"] else ""}') if not worst.empty else ""
    return (
        f'<div class="sec"><b>Chỉ số · {universe}</b><span>{vn(len(view))} mã</span></div>'
        + ind_row("Biến động thị trường",
                  f'<span class="g">▲ {vn(b["up"])}</span> <span class="y">■ {vn(b["flat"])}</span> '
                  f'<span class="r">▼ {vn(b["down"])}</span>',
                  seg_bar([(b["up"], T.UP), (b["flat"], T.REF), (b["down"], T.DOWN)]))
        + ind_row("Phân nhóm thanh khoản",
                  f'<span class="g">{counts.get("Tốt", 0)}</span><small>·</small>'
                  f'<span class="n">{counts.get("Trung bình", 0)}</span><small>·</small>'
                  f'<span class="r">{counts.get("Rủi ro", 0)}</span>',
                  seg_bar([(counts.get("Tốt", 0), T.UP), (counts.get("Trung bình", 0), T.NEUTRAL),
                           (counts.get("Rủi ro", 0), T.DOWN)])
                  + f'<div class="ind-note">tốt · trung bình · rủi ro · {locked} không đo được</div>')
        + ind_row("Spread trung vị", f'{vn(view["spread_bps"].median(), 1)}<small>bps</small>')
        + ind_row(f"Chi phí {verb.lower()} {amount_label}", f'{vn(med_cost, 1)}<small>bps</small>',
                  f'<div class="ind-note">trung vị ≈ {money(notional * med_cost / 1e4)} mỗi lệnh</div>')
        + ind_row("Không đủ chỗ trong 3 mức",
                  f'<span class="{"r" if thin else "g"}">{vn(thin)}</span><small>/ {vn(len(view))} mã</small>',
                  f'<div class="ind-note">sổ lệnh không hấp thụ hết {amount_label}</div>')
        + (f'<div class="note" style="margin-top:.55rem">{worst_txt}</div>' if worst_txt else ""))


def rank_table(ranked: pd.DataFrame, verb: str) -> str:
    """Bảng xếp hạng: thanh tiến trình nằm trong cột chi phí (bps); mã không đủ chỗ trong 3 mức: thanh sọc cam + dấu *."""
    top = max(float(ranked["cost_bps"].max()), 1e-9)
    rows = []
    for i, (sym, r) in enumerate(ranked.iterrows(), 1):
        full = bool(r["full"])
        w = max(r["cost_bps"] / top * 100, 2.0)
        bar = (f'<i style="width:{w:.1f}%;background:{T.TIER_COLOR[r["tier"]]}"></i>' if full
               else f'<i class="part" style="width:{w:.1f}%"></i>')
        px, ref = r.get("closePrice"), r.get("refPrice")
        has_px = px and px > 0 and ref and ref > 0
        col = T.price_color(px, ref, r.get("ceilingPrice"), r.get("floorPrice")) if has_px else T.DIM
        chg = f'{"+" if px >= ref else ""}{vn((px / ref - 1) * 100, 2)}%' if has_px else "–"
        tier_col = T.MUTED if r["tier"] == "Trung bình" else T.TIER_COLOR[r["tier"]]
        tip = (f'{sym}: chi phí {vn(r["cost_bps"], 1)} bps ≈ {money(r["cost_vnd"])} · khớp được {money(r["filled_vnd"])}'
               f'{"" if full else " (3 mức không đủ chỗ: chi phí thật cao hơn)"}')
        rows.append(
            f'<tr title="{tip}"><td class="rk">{i}</td><td class="t sym">{sym}</td>'
            f'<td class="t">{r.get("exchange", "HOSE")}</td><td class="t">{T.badge(r["tier"], tier_col)}</td>'
            f'<td style="color:{col}">{vn(px) if has_px else "–"}</td><td style="color:{col}">{chg}</td>'
            f'<td>{vn(r["spread_bps"], 1)}</td>'
            f'<td class="cost"><div class="cb"><div class="trk">{bar}</div>'
            f'<span class="n">{vn(r["cost_bps"], 1)}{"" if full else " *"}</span></div></td></tr>')
    return ('<table class="rank"><thead><tr><th>#</th><th class="t">Mã</th><th class="t">Sàn</th>'
            '<th class="t">Nhóm</th><th>Giá</th><th>±%</th><th>Spread (bps)</th>'
            f'<th>Chi phí {verb.lower()} (bps)</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def quote_block(sym: str, r: pd.Series) -> str:
    px, ref, ce, fl = r.get("closePrice"), r.get("refPrice"), r.get("ceilingPrice"), r.get("floorPrice")
    col = T.price_color(px, ref, ce, fl)
    if px and px > 0 and ref and ref > 0:
        d = px - ref
        sign = "+" if d > 0 else ""
        chg, pxs = f'{sign}{vn(d)} / {sign}{vn(d / ref * 100, 2)}%', vn(px)
    else:
        chg, pxs = "chưa khớp lệnh", "–"
    return (f'<div class="quote"><div><span class="sym">{sym}</span><span class="exch">· {r.get("exchange", "HOSE")}'
            f'</span></div><div style="text-align:right"><div class="px" style="color:{col}">{pxs}</div>'
            f'<div class="chg" style="color:{col}">{chg}</div></div></div>')


def range_block(r: pd.Series) -> str:
    """Thanh 'Vùng giá trong ngày': vị trí giá hiện tại giữa Sàn - Tham chiếu - Trần, đoạn sáng = thấp nhất → cao nhất."""
    fl, ce, rf = r.get("floorPrice"), r.get("ceilingPrice"), r.get("refPrice")
    px, lo, hi = r.get("closePrice"), r.get("lowPrice"), r.get("highPrice")
    ok = lambda v: v is not None and not (isinstance(v, float) and np.isnan(v)) and v > 0  # noqa: E731
    if not (ok(fl) and ok(ce) and ce > fl):
        return '<div class="sec"><b>Vùng giá trong ngày</b></div><div class="note">Chưa có giá trần/sàn để vẽ vùng giá.</div>'
    pct = lambda v: min(max((v - fl) / (ce - fl) * 100, 0.0), 100.0)  # noqa: E731
    seg = (f'<div class="seg" style="left:{pct(lo):.2f}%;width:{max(pct(hi) - pct(lo), .8):.2f}%"></div>'
           if ok(lo) and ok(hi) and hi >= lo else "")
    tick = f'<div class="tick" style="left:{pct(rf):.2f}%"></div>' if ok(rf) else ""
    dot = (f'<div class="dot2" style="left:{pct(px):.2f}%;background:{T.price_color(px, rf, ce, fl)}"></div>'
           if ok(px) else "")
    ref_lbl = (f'<span class="b" style="left:{min(max(pct(rf), 20), 80):.2f}%;color:{T.REF}">TC<br><b>{vn(rf)}</b></span>'
               if ok(rf) else "")
    sub = (f'<div class="rsub"><span>Thấp nhất <b>{vn(lo)}</b></span><span>Cao nhất <b>{vn(hi)}</b></span></div>'
           if ok(lo) and ok(hi) else "")
    return ('<div class="sec"><b>Vùng giá trong ngày</b><span>sàn · tham chiếu · trần</span></div>'
            f'<div class="rng"><div class="trk"></div>{seg}{tick}{dot}</div>'
            f'<div class="rl"><span class="a" style="color:{T.FLOOR}">Sàn<br><b>{vn(fl)}</b></span>{ref_lbl}'
            f'<span class="c" style="color:{T.CEIL}">Trần<br><b>{vn(ce)}</b></span></div>{sub}')


def kv_block(r: pd.Series) -> str:
    def val(key: str, nd: int = 0, scale: float = 1.0):
        v = r.get(key)
        return None if v is None or (isinstance(v, float) and np.isnan(v)) else v / scale

    rows: list[tuple[str, str]] = []
    for label, key, nd, scale, unit in (("Mở cửa", "openPrice", 0, 1, ""), ("Cao nhất", "highPrice", 0, 1, ""),
                                        ("Thấp nhất", "lowPrice", 0, 1, ""),
                                        ("Khối lượng khớp", "totalTradingVolume", 0, 1, ""),
                                        ("Giá trị khớp", "totalTradingValue", 2, 1e9, " tỷ")):
        v = val(key, nd, scale)
        if v is not None and v > 0:
            rows.append((label, f"{vn(v, nd)}{unit}"))
    if val("spread_bps") is not None:
        rows.append(("Spread", f'{vn(val("spread_ticks"))} bước · {vn(val("spread_bps"), 1)} bps'))
    if val("depth_bid_vnd") is not None:
        rows.append(("Độ sâu mua / bán", f'{vn(val("depth_bid_vnd", scale=1e9), 2)} / '
                                         f'{vn(val("depth_ask_vnd", scale=1e9), 2)} tỷ'))
    if val("imbalance") is not None:
        rows.append(("Mất cân bằng", vn(val("imbalance"), 2)))
    if val("foreignNetValue") is not None:
        rows.append(("Khối ngoại mua − bán", f'{vn(val("foreignNetValue", scale=1e9), 2)} tỷ'))
    if val("foreignRemain") is not None and val("foreignRoom"):
        rows.append(("Room ngoại còn lại", f'{vn(val("foreignRemain") / val("foreignRoom") * 100, 1)}%'))
    if not rows:
        return ""
    return ('<div class="sec"><b>Thông số</b></div>'
            + "".join(f'<div class="kv"><span class="l">{k}</span><span class="v">{v}</span></div>' for k, v in rows))


def book_table(r: pd.Series) -> str:
    """Sổ lệnh 3 mức như bảng giá: bán ở trên (đỏ), mua ở dưới (xanh), thanh nền = giá trị đang chờ."""
    ref, ce, fl = r.get("refPrice"), r.get("ceilingPrice"), r.get("floorPrice")
    levels = [("ask", i, r[f"askPrice{i}"], r[f"askVol{i}"]) for i in (3, 2, 1)] + \
             [("bid", i, r[f"bidPrice{i}"], r[f"bidVol{i}"]) for i in (1, 2, 3)]
    vals = [(p * v if p > 0 and v > 0 else 0.0) for _, _, p, v in levels]
    vmax = max(max(vals), 1.0)
    rows = []
    for (side, i, p, v), val in zip(levels, vals):
        if side == "bid" and i == 1:
            if r["mid"] > 0:
                rows.append(f'<tr class="mid"><td colspan="3">Giá giữa <b>{vn(r["mid"], 1)}</b> · spread '
                            f'<b>{vn(r["spread_ticks"])}</b> bước giá (<b>{vn(r["spread_bps"], 1)}</b> bps)</td></tr>')
            else:
                rows.append('<tr class="mid"><td colspan="3">Sổ lệnh một phía: không có giá giữa</td></tr>')
        name = f'{"Bán" if side == "ask" else "Mua"} {i}'
        if p > 0 and v > 0:
            rows.append(
                f'<tr class="{side}"><td class="lv">{name}</td>'
                f'<td style="color:{T.price_color(p, ref, ce, fl)};font-weight:600">{vn(p)}</td>'
                f'<td class="vol" style="--w:{val / vmax * 100:.1f}%" title="Giá trị chờ khớp ≈ {money(val)}">{vn(v)}</td></tr>')
        else:
            rows.append(f'<tr class="{side}"><td class="lv">{name}</td><td style="color:{T.DIM}">–</td>'
                        f'<td style="color:{T.DIM}">–</td></tr>')
    return ('<div class="sec"><b>Sổ lệnh 3 mức giá</b><span>thanh nền: giá trị chờ khớp</span></div>'
            '<table class="book"><thead><tr><th>Mức</th><th>Giá</th><th>Khối lượng</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def position_block(pr: dict, side: str, verb: str, amount_label: str) -> str:
    """Vị trí của mã đang xem: tốt hơn bao nhiêu % số mã cùng sàn và cùng quy mô, cho 3 chỉ số."""
    if not pr:
        return ""
    ex = pr["exchange_name"]
    items = [("spread", "Spread"), ("depth", f"Độ sâu phía {'mua' if side == 'sell' else 'bán'}"),
             ("cost", f"Chi phí {verb.lower()} {amount_label}")]
    rows = []
    for key, label in items:
        if key not in pr:
            continue
        p_ex, p_peer = pr[key]["exchange"], pr[key]["peers"]
        if np.isnan(p_ex):
            continue
        color = T.UP if p_ex >= 2 / 3 else (T.DOWN if p_ex < 1 / 3 else T.NEUTRAL)
        peer_txt = f" · <b>{p_peer:.0%}</b> mã cùng quy mô" if not np.isnan(p_peer) else ""
        rows.append(f'<div class="pos"><div class="pos-l"><span>{label}</span><span class="pos-v" style="color:{color}">'
                    f'tốt hơn {p_ex:.0%}</span></div><div class="pos-trk"><i style="width:{max(p_ex * 100, 1.5):.1f}%;'
                    f'background:{color}"></i></div><div class="pos-n">so với {vn(pr["n_exchange"] - 1)} mã {ex}'
                    f'{peer_txt}</div></div>')
    if not rows:
        return ""
    return ('<div class="sec"><b>Vị trí so với thị trường</b><span>tốt hơn bao nhiêu % số mã</span></div>'
            + "".join(rows)
            + (f'<div class="note">Cùng quy mô: {vn(pr["n_peers"])} mã cùng sàn {ex}, cùng nhóm 1/5 theo giá trị khớp '
               'trong ngày. ' if pr["n_peers"] > 1 else
               '<div class="note">Mã chưa khớp lệnh trong ngày nên không xếp được nhóm cùng quy mô. ')
            + 'Mã không đo được hoặc không đủ chỗ luôn bị xếp sau.</div>')


def big_fonts(fig: go.Figure) -> go.Figure:
    """Chữ to hơn cho các biểu đồ trong tab So sánh (trục, tên trục, nhãn khi rê chuột)."""
    fig.update_xaxes(tickfont=dict(size=14), title_font=dict(size=14))
    fig.update_yaxes(tickfont=dict(size=14), title_font=dict(size=14))
    fig.update_layout(hoverlabel=dict(font=dict(size=15)))
    return fig


CMP_COLORS = ["ACCENT", "#60A5FA", "#A78BFA", "#F59E0B", "#2DD4BF"]
CURVE_TICKS = [20e6, 100e6, 500e6, 1e9, 5e9, 10e9, 20e9]


def curve_fig(view: pd.DataFrame, syms: list[str], side: str, notional: float) -> go.Figure:
    """Đường cong chi phí: chi phí (bps) theo giá trị lệnh, mỗi mã một đường; dấu ✕ = 3 mức giá hết chỗ."""
    verb = "Bán" if side == "sell" else "Mua"
    fig = go.Figure()
    for i, s in enumerate(syms):
        color = getattr(T, CMP_COLORS[i]) if CMP_COLORS[i] == "ACCENT" else CMP_COLORS[i]
        cc = D.cost_curve(view.loc[s], side)
        if cc.empty:
            continue
        money_txt = [money(q) for q in cc["notional"]]
        fig.add_trace(go.Scatter(
            x=cc["notional"], y=cc["cost_bps"], mode="lines", name=s, line=dict(color=color, width=2.6 if i == 0 else 2),
            customdata=money_txt,
            hovertemplate=f"<b>{s}</b> · {verb} %{{customdata}}: %{{y:.1f}} bps<extra></extra>"))
        if not cc["full"].iloc[-1]:
            last = cc.iloc[-1]
            fig.add_trace(go.Scatter(
                x=[last["notional"]], y=[last["cost_bps"]], mode="markers", showlegend=False,
                marker=dict(symbol="x", size=11, color=color, line=dict(width=2, color=color)),
                hovertemplate=f"<b>{s}</b>: 3 mức giá hết chỗ ở lệnh {money(last['notional'])}<extra></extra>"))
    fig.add_vline(x=notional, line=dict(color=T.MUTED, width=1, dash="dot"))
    fig.update_xaxes(type="log", tickvals=CURVE_TICKS,
                     ticktext=["20 triệu", "100 triệu", "500 triệu", "1 tỷ", "5 tỷ", "10 tỷ", "20 tỷ"],
                     title_text=f"Giá trị lệnh {verb.lower()} ngay", title_font=dict(color=T.MUTED, size=11))
    fig.update_yaxes(title_text="Chi phí (bps)", title_font=dict(color=T.MUTED, size=11), rangemode="tozero")
    fig = big_fonts(T.plot_layout(fig, 400))
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.08, x=0, font=dict(color=T.TEXT, size=15),
                                                   bgcolor="rgba(0,0,0,0)"))
    return fig


def compare_html(tbl: pd.DataFrame, syms: list[str]) -> str:
    """Bảng đặt cạnh nhau: ô tốt nhất mỗi dòng màu xanh, kém nhất màu đỏ; '*' = 3 mức không đủ chỗ (cận dưới)."""
    def fmt(label: str, v: float) -> str:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "–"
        if "%" in label:
            return f"{vn(v, 1)}%"
        if "bps" in label or "Mất cân bằng" in label:
            return vn(v, 1) if "bps" in label else vn(v, 2)
        if "tỷ" in label:
            return vn(v, 2)
        return vn(v)

    head = "".join(f'<th>{s}</th>' for s in syms)
    body = []
    for _, r in tbl.iterrows():
        vals = {s: r[s] for s in syms}
        rank = {s: (v + (0 if r[f"{s}_full"] else 1e6)) if r["better"] == "low" else v
                for s, v in vals.items() if v == v}  # v == v: bỏ NaN
        best = worst = None
        if r["better"] and len(rank) >= 2 and len(set(rank.values())) > 1:
            pick_best = min if r["better"] == "low" else max
            pick_worst = max if r["better"] == "low" else min
            best, worst = pick_best(rank, key=rank.get), pick_worst(rank, key=rank.get)
        cells = []
        for s in syms:
            style = (f' style="color:{T.UP};font-weight:700"' if s == best
                     else f' style="color:{T.DOWN};font-weight:700"' if s == worst else "")
            star = "" if r[f"{s}_full"] else " *"
            cells.append(f'<td{style}>{fmt(r["metric"], vals[s])}{star if vals[s] == vals[s] else ""}</td>')
        body.append(f'<tr><td class="t">{r["metric"]}</td>{"".join(cells)}</tr>')
    return (f'<table class="rank cmp"><thead><tr><th class="t">Chỉ số</th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table>')


@st.cache_data(show_spinner=False)
def _day_summary(day: str, eod_mtime: float) -> pd.DataFrame:
    """Tóm tắt một phiên đã kết thúc (bộ đệm trên đĩa ở data_clean/daily; eod_mtime để làm mới nếu ghi lại)."""
    from src.app import multiday as MD
    return MD.day_summary(day)


MD_METRICS = {"Chi phí": ("cost_bps", "bps", 1), "Spread": ("spread_bps", "bps", 1),
              "Độ sâu": ("depth_vnd", "tỷ", 2), "% thời gian một phía": ("one_sided_pct", "%", 1)}


def render_multiday(syms: list[str], side: str, verb: str, notional: float, amount_label: str) -> None:
    """Qua nhiều phiên: mỗi mã ổn định hay chỉ tốt/xấu trong một ngày."""
    from src.app import multiday as MD

    done = sorted(d for d in days if MD.finished(d))
    live_today = [d for d in days if not MD.finished(d)]
    html(f'<div class="sec"><b>Qua nhiều phiên · {len(done)} phiên đã kết thúc</b><span>mỗi phiên tính trên giờ khớp '
         'lệnh liên tục · chi phí đo mỗi 15 phút, lấy trung vị</span></div>')
    if len(done) < 2:
        html('<div class="note">Cần ít nhất 2 phiên đã kết thúc để so sánh qua thời gian.</div>')
        return
    pending = [d for d in done if not (MD.SUMMARY_DIR / f"{d}_v{MD.SUMMARY_VERSION}.csv.gz").exists()]
    msg = (f"Đang tổng hợp {len(pending)} phiên lần đầu (khoảng {len(pending) * 7} giây; các lần sau mở ngay)..."
           if pending else "Đang đọc tóm tắt các phiên...")
    with st.spinner(msg):
        sums = {d: _day_summary(d, (D.DATA_DIR / d / "eod.json").stat().st_mtime) for d in done}
    p = MD.panel(sums, syms, side, notional)
    if p.empty:
        html('<div class="note">Các mã đã chọn chưa có dữ liệu trong giờ khớp lệnh liên tục ở các phiên trước.</div>')
        return
    label = st.segmented_control("Chỉ số theo phiên", list(MD_METRICS), default="Chi phí", key="md_metric") or "Chi phí"
    col, unit, nd = MD_METRICS[label]
    title = f"Chi phí {verb.lower()} {amount_label}" if label == "Chi phí" else label
    fig = go.Figure()
    for i, s in enumerate(syms):
        part = p[p["symbol"] == s]
        if part.empty:
            continue
        y = part[col] / (1e9 if col == "depth_vnd" else 1)
        color = getattr(T, CMP_COLORS[i]) if CMP_COLORS[i] == "ACCENT" else CMP_COLORS[i]
        fig.add_trace(go.Scatter(
            x=[pd.Timestamp(d).strftime("%d/%m") for d in part["day"]], y=y, mode="lines+markers", name=s,
            line=dict(color=color, width=2.6 if i == 0 else 2), marker=dict(size=7, color=color),
            hovertemplate=f"<b>{s}</b> · %{{x}}: %{{y:.{nd}f}} {unit}<extra></extra>"))
    fig.update_xaxes(type="category", showgrid=False, categoryorder="array",
                     categoryarray=[pd.Timestamp(d).strftime("%d/%m") for d in done])  # luôn theo thứ tự ngày
    fig.update_yaxes(title_text=f"{title} ({unit})", title_font=dict(color=T.MUTED, size=11), rangemode="tozero")
    fig = big_fonts(T.plot_layout(fig, 360))
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.1, x=0, font=dict(color=T.TEXT, size=15),
                                                   bgcolor="rgba(0,0,0,0)"))
    st.plotly_chart(fig, config=PLOT_CFG, width="stretch")
    html(compare_html(MD.summary_table(p, syms, side, amount_label), syms))
    note = ("Phiên hôm nay chưa kết thúc nên chưa được tính. " if live_today else "")
    html(f'<div class="note">{note}"Độ dao động" là độ lệch chuẩn chi phí giữa các phiên: càng nhỏ thì thanh khoản '
         'càng ổn định, không phải chỉ tốt trong một ngày. % thời gian không đủ chỗ: tỷ lệ lần đo (mỗi 15 phút) mà '
         '3 mức giá không hấp thụ hết lệnh.</div>')


ALERT_KINDS = [
    ("Khóa thanh khoản", "bên đối ứng trống: lệnh không khớp được ngay", "DOWN"),
    ("Không đủ chỗ", "3 mức giá không hấp thụ hết lệnh đang chọn", "WARN"),
    ("Spread bất thường", "spread hiện tại vượt P90 của chính mã trong ngày", "REF"),
]
ALERT_SHOW = 8


def alerts_block(al: pd.DataFrame, verb: str, amount_label: str, off_hours: bool) -> str:
    """Khu vực cảnh báo: 3 loại, mỗi loại ghi rõ ngưỡng (cơ sở) và các mã nghiêm trọng nhất."""
    note = (' · <span style="color:%s">ngoài giờ khớp lệnh liên tục: sổ lệnh là phần còn lại sau phiên, '
            'chỉ để tham khảo</span>' % T.WARN) if off_hours else ""
    cols = []
    for kind, basis, ckey in ALERT_KINDS:
        color = getattr(T, ckey)
        part = al[al["kind"] == kind] if not al.empty else al
        n = len(part)
        if n:
            body = "".join(
                f'<tr><td class="t sym">{r.symbol}</td><td class="t">{r.exchange}</td>'
                f'<td class="t why">{r.reason}</td></tr>' for r in part.head(ALERT_SHOW).itertuples())
            more = (f'<div class="note">… và {vn(n - ALERT_SHOW)} mã khác (xem tab Bảng giá thanh khoản)</div>'
                    if n > ALERT_SHOW else "")
            table = f'<table class="rank alr-t"><tbody>{body}</tbody></table>{more}'
        else:
            table = '<div class="note">Không có mã nào.</div>'
        cols.append(f'<div class="alr"><div class="alr-h"><span class="alr-dot" style="background:{color}"></span>'
                    f'<b>{kind}</b><span class="alr-n" style="color:{color if n else T.MUTED}">{vn(n)}</span></div>'
                    f'<div class="alr-basis">Ngưỡng: {basis}</div>{table}</div>')
    return (f'<div class="sec first"><b>Cảnh báo thanh khoản · {verb.lower()} ngay {amount_label}</b>'
            f'<span>mỗi cảnh báo dùng ngưỡng có cơ sở, không đặt tùy ý{note}</span></div>'
            f'<div class="alr-grid">{"".join(cols)}</div>')


# ---------------------------------------------------------------- không có dữ liệu nào
def _has_book(day: str) -> bool:
    """Ngày có sổ lệnh do bộ ghi lưu (bỏ qua ngày chỉ có nến lịch sử)."""
    folder = D.DATA_DIR / day
    return any((folder / n).exists() for n in ("latest_market.json", "eod.json", "rest_snapshots.jsonl",
                                               "market_snapshots.jsonl.gz"))


days = [d for d in D.available_days() if _has_book(d)]
if not days:
    html(header("Chưa có dữ liệu", T.WARN, False, "–", "chưa có sổ lệnh", False))
    html('<div class="empty"><b>Chưa có sổ lệnh nào trong data_raw</b><br><br>'
         'Ghi một phiên: <code>python -m src.ssi_api.stream --until 15:05</code></div>')
    st.stop()

with_data = [d for d in days if D.has_data(d)]
AUTO = bool(st.session_state.get("auto", False))


@st.fragment(run_every=30 if AUTO else None)
def body() -> None:
    hdr = st.container(key="hdr_slot")

    # ================= thanh bộ lọc ngang ngay dưới tiêu đề
    with st.container(key="filterbar"):
        f1, f2, f3, f4, f5, f6 = st.columns([1.2, 1.9, 1.5, 1.0, 1.0, 1.2], vertical_alignment="bottom")
        cur_mode = "Tối" if T.MODE == "dark" else "Sáng"
        mode_pick = f5.segmented_control("Giao diện", ["Tối", "Sáng"], default=cur_mode, key="ui_mode") or cur_mode
        if mode_pick != cur_mode:  # ghi lựa chọn cho Streamlit rồi tải lại trang để mọi thành phần đổi màu
            set_theme("Dark" if mode_pick == "Tối" else "Light")
        day = f1.selectbox("Ngày", days, index=days.index(with_data[0]) if with_data else 0, key="day",
                           format_func=lambda d: pd.Timestamp(d).strftime("%d/%m/%Y")
                           + ("" if d in with_data else " · trống"))
        universe = f2.pills("Phạm vi sàn", D.UNIVERSES, default="Tất cả", selection_mode="single", key="universe") \
            or "Tất cả"
        amount_label = f3.select_slider("Giá trị lệnh", list(NOTIONALS), value="1 tỷ", key="amount")
        side_label = f4.segmented_control("Chiều", ["Bán", "Mua"], default="Bán", key="side") or "Bán"
        f6.toggle("Tự cập nhật 30 giây", key="auto",
                  help="Đọc lại dữ liệu mỗi 30 giây. Bật trong giờ giao dịch khi bộ ghi đang chạy.")

    with st.container(key="cols3"):
        cl, cm, cr = st.columns([1.0, 2.5, 1.35], gap="small")

    if bool(st.session_state.get("auto", False)) != AUTO:
        st.rerun()  # đổi chế độ tự cập nhật cần chạy lại toàn trang để đặt lại chu kỳ
    notional, side = NOTIONALS[amount_label], ("sell" if side_label == "Bán" else "buy")
    verb = "Bán" if side == "sell" else "Mua"

    stamp = _stamp(day)
    df, source = _load(day, stamp)
    stt = D.status(df, source)
    color = T.UP if stt.live else (T.DIM if stt.has_data else T.WARN)
    when = stt.last_ts.strftime("%H:%M:%S") + (f" · {stt.last_ts:%d/%m}" if stt.last_ts else "") if stt.last_ts else "–"
    off_hours = bool(stt.has_data and (df["session"] != "LO").all())
    hdr.markdown(header(stt.label, color, stt.live, when, source, off_hours), unsafe_allow_html=True)

    def notice(title: str, text: str) -> None:
        with cm:
            html(f'<div class="empty"><b>{title}</b><br><br>{text}</div>')

    if not stt.has_data:
        q = D.quality(D.DATA_DIR / day)
        notice(f"Ngày {pd.Timestamp(day):%d/%m/%Y} chưa có sổ lệnh đọc được",
               f'Sự kiện ghi nhận: {q["stale"]} lần ngừng nhận tin, {q["resubscribe_error"]} lỗi đăng ký lại, '
               f'{q["write_error"]} lỗi ghi file.<br>Chọn ngày khác ở ô "Ngày", hoặc kiểm tra kết nối: '
               '<code>python -m src.ssi_api.check</code>')
        return

    vn30 = _vn30(day, stamp)
    m = D.filter_universe(D.snapshot_metrics(df), universe, vn30)
    if m.empty:
        have = ", ".join(sorted(df["exchange"].unique())) if "exchange" in df else "VN30"
        notice(f'Ngày {pd.Timestamp(day):%d/%m/%Y} không có dữ liệu cho phạm vi "{universe}"',
               f"Dữ liệu ngày này chỉ có: {have}. Chọn phạm vi khác.")
        return
    cost = D.exit_cost(m, notional, side)
    view = m.join(cost)

    # ================= cột trái: chỉ số tổng quan
    with cl:
        html(indicators(view, universe, notional, amount_label, verb))

    # ================= cột giữa: biểu đồ xếp hạng
    order = view.assign(sort_key=view["cost_bps"].fillna(1e9), part=~view["full"]) \
                .sort_values(["part", "sort_key"], ascending=[False, False])
    ranked_all = order.dropna(subset=["cost_bps"])
    with cm:
        h1, h2 = st.columns([1.5, 1], vertical_alignment="center")
        h1.markdown(f'<div class="sec first" style="border:none;padding:0"><b>Xếp hạng chi phí {verb.lower()} ngay '
                    f'{amount_label}</b></div>', unsafe_allow_html=True)
        if len(ranked_all) > TOP:
            which = h2.segmented_control("Hiển thị", ["Rủi ro nhất", "Tốt nhất"], default="Rủi ro nhất", key="which",
                                         label_visibility="collapsed") or "Rủi ro nhất"
            ranked = ranked_all.head(TOP) if which == "Rủi ro nhất" else ranked_all.tail(TOP)
        else:
            ranked = ranked_all
        html(f'<div style="border-bottom:1px solid {T.LINE};margin-bottom:.3rem"></div>')
        if ranked.empty:
            html('<div class="note">Không có mã nào đo được chi phí trong phạm vi này.</div>')
        else:
            html(rank_table(ranked, verb))
        html(f'<div class="legend"><span><i style="background:{T.UP}"></i>Tốt · 1/3 rẻ nhất</span>'
             f'<span><i style="background:{T.NEUTRAL}"></i>Trung bình</span>'
             f'<span><i style="background:{T.DOWN}"></i>Rủi ro · 1/3 đắt nhất</span>'
             '<span><i class="dash"></i>* không đủ chỗ trong 3 mức: chi phí thật cao hơn</span></div>')

    # ================= cột phải: mã đang xem
    with cr:
        html('<div class="sec first"><b>Mã đang xem</b></div>')
        sym = st.selectbox("Mã cổ phiếu", list(order.index), index=0, key="sym", label_visibility="collapsed")
        r, c = view.loc[sym], cost.loc[sym]
        html(quote_block(sym, r))
        html(range_block(r))
        # thẻ kết luận nằm ngay dưới "Vùng giá trong ngày"
        if np.isnan(c["cost_bps"]):
            html(f'<div class="answer bad"><div class="q">{verb} ngay {amount_label} {sym}</div>'
                 '<div class="a">Không đo được</div><div class="note">Sổ lệnh một phía '
                 '(giá trần/sàn) hoặc trống: đây là trạng thái "khóa thanh khoản".</div></div>')
        else:
            warn = ("" if c["full"] else
                    f'<div class="note" style="color:{T.DOWN}">3 mức giá chỉ hấp thụ {money(c["filled_vnd"])}; '
                    'phần còn lại khớp ở giá xa hơn nên chi phí thật cao hơn.</div>')
            html(f'<div class="answer{"" if c["full"] else " bad"}"><div class="q">{verb} ngay {amount_label} {sym} '
                 f'sẽ mất khoảng</div><div class="a">{vn(c["cost_bps"], 1)} bps <span>≈ {money(c["cost_vnd"])}</span>'
                 f'</div><div class="note">{T.badge(c["tier"], T.TIER_COLOR[c["tier"]] if c["tier"] != "Trung bình" else T.MUTED)}'
                 f'</div>{warn}</div>')
        html(position_block(D.percentile_ranks(view, sym, side), side, verb, amount_label))
        html(kv_block(r))
        html(book_table(r))
        with st.expander("Cách tính · khớp từng mức giá"):
            walk = D.walk_book(r, notional, side)
            st.dataframe(walk, hide_index=True, width="stretch", column_config={
                "Giá": st.column_config.NumberColumn(format="localized"),
                "KL chờ": st.column_config.NumberColumn(format="localized"),
                "KL khớp": st.column_config.NumberColumn(format="localized"),
                "Giá trị khớp": st.column_config.NumberColumn(format="localized")})
            filled, shares = walk["Giá trị khớp"].sum(), walk["KL khớp"].sum()
            if shares and r["mid"] > 0:
                vwap = filled / shares
                html(f'<div class="note">VWAP = {vn(filled)} / {vn(shares)} = <b>{vn(vwap, 2)}</b><br>'
                     f'Chi phí = |VWAP − giá giữa| / giá giữa = |{vn(vwap, 2)} − {vn(r["mid"], 1)}| / '
                     f'{vn(r["mid"], 1)} = <b>{vn(abs(vwap - r["mid"]) / r["mid"] * 1e4, 1)} bps</b></div>')

    # ================= cảnh báo thanh khoản (toàn chiều ngang, dưới 3 cột)
    intra = _intraday(day, int(stamp // 300))
    if not intra.empty:
        intra = intra[intra["symbol"].isin(m.index)]  # theo phạm vi đang chọn
    with st.container(key="alerts"):
        html(alerts_block(D.alerts(view, intra, notional, side), verb, amount_label, off_hours))

    # ================= bên dưới: tab chi tiết
    with st.container(key="below"):
        t1, tc, t2, t3, t4, t6 = st.tabs(["Bảng giá thanh khoản", "So sánh", "Trong phiên", "Kiểm chứng",
                                          "Phương pháp", "Dự báo"])
        with t6:
            render_forecast()

        with tc:
            html(f'<div class="sec first"><b>So sánh thanh khoản giữa các mã</b><span>mặc định: {sym} và 4 mã cùng sàn có '
                 'giá trị khớp gần nhất</span></div>')
            default = [sym] + D.auto_peers(view, sym, 4)
            chosen = st.multiselect("Chọn tối đa 5 mã", list(order.index), default=default, max_selections=5,
                                    key=f"cmp_{sym}", placeholder="Gõ mã để thêm")
            if len(chosen) < 2:
                html('<div class="empty"><b>Chọn ít nhất 2 mã để so sánh</b></div>')
            else:
                html(f'<div class="sec"><b>Đường cong chi phí · {verb.lower()} ngay</b><span>đường càng thấp và phẳng càng '
                     f'dễ giao dịch · ✕ = 3 mức giá hết chỗ · đường chấm: lệnh {amount_label} đang chọn</span></div>')
                st.plotly_chart(curve_fig(view, chosen, side, notional), config=PLOT_CFG, width="stretch")
                no_curve = [s for s in chosen if not (view.loc[s, "mid"] > 0)]
                if no_curve:
                    html(f'<div class="note">Không vẽ được {", ".join(no_curve)}: sổ lệnh một phía (không có giá giữa).'
                         '</div>')
                html('<div class="sec"><b>Bảng so sánh</b><span>xanh: tốt nhất · đỏ: kém nhất trong các mã đã chọn · '
                     '* không đủ chỗ trong 3 mức (chi phí thật cao hơn)</span></div>')
                html(compare_html(D.compare_table(view, chosen, intra, side), chosen))
                html('<div class="note">Chi phí tính bằng cách khớp lệnh lần lượt qua 3 mức giá của sổ lệnh tại thời điểm '
                     'xem; spread trung vị và % thời gian một phía tính trên dữ liệu trong ngày theo từng phút.</div>')
                render_multiday(chosen, side, verb, notional, amount_label)

        with t1:
            h1, h2 = st.columns([3, 1], vertical_alignment="bottom")
            h1.markdown(f'<div class="sec" style="border:none"><b>{vn(len(order))} mã · sắp xếp theo rủi ro giảm dần'
                        '</b></div>', unsafe_allow_html=True)
            q = h2.text_input("Tìm mã", placeholder="Tìm mã: HPG, SHS, BSR", label_visibility="collapsed",
                              key="search").strip().upper()
            tbl = order
            if q:
                wanted = [s.strip() for s in q.replace(" ", ",").split(",") if s.strip()]
                tbl = order[[any(s.startswith(w_) for w_ in wanted) for s in order.index]]
            has_px = (tbl["closePrice"] > 0) & (tbl["refPrice"] > 0)
            table = pd.DataFrame({
                "Sàn": tbl["exchange"] if "exchange" in tbl else "HOSE",
                "Nhóm": tbl["tier"],
                "Giá": tbl["closePrice"].where(has_px),
                "±%": ((tbl["closePrice"] / tbl["refPrice"] - 1) * 100).where(has_px),
                "Mua 1": tbl["bidPrice1"], "Bán 1": tbl["askPrice1"],
                "Spread (bước)": tbl["spread_ticks"], "Spread (bps)": tbl["spread_bps"],
                "Sâu mua (tỷ)": tbl["depth_bid_vnd"] / 1e9, "Sâu bán (tỷ)": tbl["depth_ask_vnd"] / 1e9,
                "Mất cân bằng": tbl["imbalance"], f"Chi phí {verb.lower()} (bps)": tbl["cost_bps"],
                "Đủ chỗ": tbl["full"]})
            table.index.name = "Mã"

            # Streamlit luôn hiện "None" ở ô số bị trống, nên các cột số được đổi sẵn thành chữ kiểu Việt Nam
            # (1.234,5) với ô trống là "–", căn phải. Bảng đã sắp theo rủi ro nên không cần sắp lại theo số.
            fmt = {"Giá": vn, "Mua 1": vn, "Bán 1": vn,
                   "±%": lambda v: f"{'+' if v > 0 else ''}{vn(v, 2)}%",
                   "Spread (bước)": vn, "Spread (bps)": lambda v: vn(v, 1),
                   "Sâu mua (tỷ)": lambda v: vn(v, 2), "Sâu bán (tỷ)": lambda v: vn(v, 2),
                   f"Chi phí {verb.lower()} (bps)": lambda v: vn(v, 1)}
            disp = table.copy()
            for col, f in fmt.items():
                disp[col] = ["–" if pd.isna(v) else f(v) for v in table[col]]
            pct_css = [f"color: {T.DIM}" if pd.isna(v) else
                       f"color: {T.UP if v > 0 else T.DOWN if v < 0 else T.REF}; font-weight: 600" for v in table["±%"]]
            tier_css = {"Tốt": T.UP, "Trung bình": T.MUTED, "Rủi ro": T.DOWN, "Không đo được": T.DIM}
            styled = (disp.style.apply(lambda _: pct_css, subset=["±%"])
                      .map(lambda v: f"color: {tier_css.get(v, T.TEXT)}; font-weight: 600", subset=["Nhóm"])
                      .map(lambda v: f"color: {T.DIM if v == '–' else T.UP}", subset=["Mua 1"])
                      .map(lambda v: f"color: {T.DIM if v == '–' else T.DOWN}", subset=["Bán 1"]))
            st.dataframe(styled, width="stretch", height=430, column_config={
                **{c: st.column_config.TextColumn(alignment="right") for c in fmt},
                "Mất cân bằng": st.column_config.ProgressColumn(min_value=-1, max_value=1, format="%.2f",
                                                                 help="+1: áp đảo bên mua · −1: áp đảo bên bán"),
                "Đủ chỗ": st.column_config.CheckboxColumn(help="3 mức giá có hấp thụ hết lệnh không")})
            html('<div class="note">Nhóm chia theo tam phân vị chi phí trong phạm vi đang chọn tại thời điểm xem, '
                 'không dùng ngưỡng đặt tùy ý. Mã không đủ chỗ trong 3 mức giá luôn xếp nhóm Rủi ro.</div>')

        with t2:
            intra = _intraday(day, int(stamp // 300))
            if not intra.empty:
                intra = intra[intra["symbol"].isin(m.index)]  # theo phạm vi đang chọn
            if intra.empty:
                html('<div class="empty"><b>Chưa có dữ liệu trong giờ khớp lệnh liên tục cho ngày này</b><br><br>'
                     'Biểu đồ trong phiên cần bộ ghi chạy trong giờ giao dịch (9:15–11:30, 13:00–14:30).<br>'
                     'Ngày chỉ có ảnh cuối ngày sẽ không hiển thị phần này để tránh hiểu nhầm.</div>')
            else:
                agg = intra.groupby("t")["spread_bps"].agg(med="median", q1=lambda s: s.quantile(.25),
                                                           q3=lambda s: s.quantile(.75)).reset_index()
                one = intra[intra["symbol"] == sym]
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=agg["t"], y=agg["q3"], line=dict(width=0), hoverinfo="skip"))
                fig.add_trace(go.Scatter(x=agg["t"], y=agg["q1"], fill="tonexty", fillcolor=rgba(T.MUTED, .16),
                                         line=dict(width=0), hoverinfo="skip"))
                fig.add_trace(go.Scatter(x=agg["t"], y=agg["med"], line=dict(color=T.MUTED, width=1.5),
                                         hovertemplate=f"Trung vị {universe}: %{{y:.1f}} bps<extra></extra>"))
                fig.add_trace(go.Scatter(x=one["t"], y=one["spread_bps"], line=dict(color=T.ACCENT, width=2.2),
                                         hovertemplate=f"{sym}: %{{y:.1f}} bps<extra></extra>"))
                fig.update_yaxes(title_text="Spread (bps)", title_font=dict(color=T.MUTED, size=11))
                a, b = st.columns([1.2, 1])
                with a, st.container(key="panel_intra1"):
                    html(f'<div class="sec"><b>Spread theo phút · {sym}</b><span>vùng xám: 50% số mã ở giữa · '
                         f'đường xám: trung vị {universe}</span></div>')
                    st.plotly_chart(T.plot_layout(fig, 330), config=PLOT_CFG, width="stretch")
                heat = intra.assign(t15=intra["t"].dt.floor("15min")) \
                            .pivot_table(index="symbol", columns="t15", values="spread_bps", aggfunc="median")
                heat = heat.loc[heat.median(axis=1).sort_values().index]
                if len(heat) > 20:  # nhiều mã: chỉ vẽ 20 mã có spread trung vị cao nhất
                    heat = heat.tail(20)
                fig = go.Figure(go.Heatmap(z=heat.values, x=[t.strftime("%H:%M") for t in heat.columns], y=heat.index,
                                           colorscale=[[0, T.GRID], [.5, T.REF], [1, T.DOWN]],
                                           colorbar=dict(title="bps", thickness=8, outlinewidth=0,
                                                         tickfont=dict(color=T.MUTED)),
                                           hovertemplate="%{y} · %{x}<br>Spread %{z:.1f} bps<extra></extra>"))
                fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(family=T.MONO, size=10))
                fig.update_xaxes(showgrid=False)
                with b, st.container(key="panel_intra2"):
                    html('<div class="sec"><b>Bản đồ nhiệt spread · 15 phút</b><span>tối đa 20 mã spread cao nhất'
                         '</span></div>')
                    st.plotly_chart(T.plot_layout(fig, 330), config=PLOT_CFG, width="stretch")

        with t3:
            a, b = st.columns([1.3, 1])
            with a, st.container(key="panel_inv"):
                html('<div class="sec"><b>Bất biến tài chính</b><span>luôn phải đúng nếu dữ liệu và công thức đúng'
                     '</span></div>')
                html("".join(
                    f'<div class="check"><span style="color:{T.UP if ok else T.DOWN};font-weight:700">'
                    f'{"✓" if ok else "✕"}</span><span>{name}'
                    f'{f"<br><span class=note>{detail[:300]}</span>" if detail else ""}</span></div>'
                    for name, ok, detail in D.invariant_results(m)))
            with b:
                q = D.quality(D.DATA_DIR / day)
                incidents = q["stale"] + q["resubscribe_error"] + q["write_error"]
                html('<div class="kpis" style="grid-template-columns:1fr">'
                     + T.kpi("Ảnh sổ lệnh đã chụp",
                             f'{vn(q["vn30_snapshots"])}<small>VN30</small> {vn(q["market_snapshots"])}'
                             '<small>toàn thị trường</small>',
                             'VN30 mỗi 5 giây · toàn thị trường mỗi 60 giây',
                             T.ACCENT)
                     + T.kpi("Sự cố được ghi nhận", f"{incidents}",
                             f'{q["stale"]} lần ngừng nhận tin · {q["resubscribe_error"]} lỗi đăng ký lại · '
                             f'{q["write_error"]} lỗi ghi file', T.DOWN if incidents else T.UP)
                     + T.kpi("Số ngày đã thu", f'{len(with_data)}<small>/ {len(days)} thư mục có dữ liệu</small>',
                             "Đề khuyến nghị tối thiểu 5 phiên, ưu tiên 10", T.REF)
                     + '</div>')

        with t4, st.container(key="panel_method"):
            st.markdown(r"""
**Dữ liệu** — SSI FastConnect: sổ lệnh 3 mức giá của toàn bộ cổ phiếu HOSE, HNX, UPCOM (bỏ chứng quyền, ETF,
trái phiếu). VN30 chụp mỗi 5 giây, toàn thị trường mỗi 60 giây (luồng WebSocket `quote` của SSI). Thời gian theo giờ Việt Nam (UTC+7).

**Công thức**
- Giá giữa: $\text{mid} = (\text{bid}_1 + \text{ask}_1)/2$
- Spread: $(\text{ask}_1 - \text{bid}_1)/\text{mid} \times 10^4$ bps; quy đổi ra số bước giá theo sàn (HOSE: 10đ / 50đ / 100đ theo mức giá; HNX, UPCOM: 100đ)
- Độ sâu: $\sum_{i=1}^{3} \text{giá}_i \times \text{KL}_i$ mỗi bên
- Mất cân bằng: $(\text{Sâu}_\text{mua} - \text{Sâu}_\text{bán}) / (\text{Sâu}_\text{mua} + \text{Sâu}_\text{bán}) \in [-1, 1]$
- Chi phí thoát hàng: khớp lệnh X đồng lần lượt qua từng mức giá, $\text{chi phí} = |\text{VWAP} - \text{mid}|/\text{mid}$
- Nhóm Tốt / Trung bình / Rủi ro: tam phân vị chi phí trong phạm vi tại thời điểm xem

**Màu giá** theo bảng giá Việt Nam: xanh lá tăng · đỏ giảm · vàng tham chiếu · tím trần · xanh lơ sàn.

**Giới hạn**
- Chỉ thấy 3 mức giá: với lệnh lớn hơn độ sâu 3 mức, chi phí là **cận dưới** (dấu \*, viền cam nét đứt).
- Không tính phí giao dịch, thuế, và phản ứng của người khác khi thấy lệnh lớn.
- Ảnh chụp ngoài giờ khớp lệnh liên tục (ATO, ATC, sau phiên) không phản ánh thanh khoản trong phiên.
- Số phiên thu thập còn ít; kết luận theo thời gian chỉ mang tính tham khảo.

*Công cụ phân tích học thuật, **không phải khuyến nghị đầu tư**. Không đặt lệnh thật.*
""")


body()
html(f'<p class="note" style="text-align:center;margin-top:1rem;color:{T.DIM}">Dữ liệu: SSI FastConnect · '
     'Công cụ phân tích học thuật, không phải khuyến nghị đầu tư</p>')
