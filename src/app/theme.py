"""Bảng màu, font và CSS của dashboard: giao diện tối (Cinnabar) và giao diện sáng."""
from __future__ import annotations

from string import Template

# Be Vietnam Pro: font hình học thiết kế riêng cho tiếng Việt (dấu đẹp, đậm nét ở tiêu đề kiểu Cinnabar).
# Inter cho con số: có chữ số đều độ rộng (tabular-nums) nên cột số thẳng hàng.
FONT = '"Be Vietnam Pro", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif'
MONO = '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif'

PALETTES = {
    # "Cinnabar": nền đen ánh đỏ son, thẻ tối viền sáng đỏ ở mép trên, từ khóa tô đỏ son
    "dark": dict(BG="#080505", CARD="#110B0B", TEXT="#F3EEED", SUB="#BCADAA", MUTED="#8F807D", DIM="#5F5351",
                 LINE="#2A1D1C", GRID="#1D1413", FIELD="#170F0E", HOVER="#221615", UP="#10B981", DOWN="#F04452",
                 REF="#EAB308", CEIL="#C77DFF", FLOOR="#06B6D4", WARN="#FF9F0A", ACCENT="#FF5A47",
                 NEUTRAL="#94A3B8", STRONG="#FFFFFF", BADBG="rgba(240,68,82,.12)"),
    "light": dict(BG="#F8FAFC", CARD="#FFFFFF", TEXT="#0F172A", SUB="#475569", MUTED="#64748B", DIM="#94A3B8",
                  LINE="#E2E8F0", GRID="#EEF2F7", FIELD="#F8FAFC", HOVER="#F1F5F9", UP="#10B981", DOWN="#EF4444",
                  REF="#EAB308", CEIL="#8B5CF6", FLOOR="#06B6D4", WARN="#E87A00", ACCENT="#2563EB",
                  NEUTRAL="#94A3B8", STRONG="#0F172A", BADBG="#FEF2F2"),
}

MODE = "dark"
BG = CARD = TEXT = SUB = MUTED = DIM = LINE = GRID = FIELD = HOVER = UP = DOWN = REF = CEIL = FLOOR = WARN = ""
ACCENT = NEUTRAL = STRONG = BADBG = ""
TIER_COLOR: dict[str, str] = {}


def apply(mode: str) -> str:
    """Chọn bảng màu 'dark' hoặc 'light' (mặc định tối nếu không rõ)."""
    global MODE, TIER_COLOR
    MODE = mode if mode in PALETTES else "dark"
    g = globals()
    g.update(PALETTES[MODE])
    TIER_COLOR = {"Tốt": UP, "Trung bình": NEUTRAL, "Rủi ro": DOWN, "Không đo được": LINE}
    return MODE


apply("dark")

_CSS = Template("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, button, input, select, textarea, [data-testid="stWidgetLabel"] p,
[data-baseweb="tab"], [data-testid="stMarkdownContainer"] { font-family: $FONT; }
table, .ind .v, .kpi .v, .answer .a, .alr-n, .quote .px, .quote .chg, .hdr .upd, .rl b, .rsub b, .kv .v,
.cb .n, .num, .mono { font-family: $MONO; font-variant-numeric: tabular-nums; font-feature-settings: "tnum"; }
table td.sym, table td.t, table td.why, table.book td.lv, table.book tr.mid td { font-family: $FONT; }
html, body, .stApp { -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }
[data-testid="stAppViewContainer"], [data-testid="stApp"] { background: $BG; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stDecoration"], footer, [data-testid="stStatusWidget"] { display: none; }
.block-container { padding: 2.6rem 1.4rem 2rem; max-width: 1680px; }
[data-testid="stVerticalBlock"] { gap: .6rem; }
p, li, label, .stMarkdown { color: $TEXT; }
code { background: $FIELD !important; color: $ACCENT !important; border-radius: 4px; }
.num, .mono, table, .kpi .v, .ind .v, .answer .a { font-variant-numeric: tabular-nums; }

/* ---- tiêu đề */
.hdr { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
    padding-bottom: .2rem; margin-bottom: 1.6rem; }  /* chừa khoảng trống trước thanh bộ lọc */
.hdr .name { font-size: clamp(32px, 3.1vw, 48px); font-weight: 800; letter-spacing: -.035em; color: $STRONG;
    line-height: 1.04; margin: .1rem 0 .3rem; }
.hdr .sub { font-size: 12px; font-weight: 400; color: $MUTED; margin-top: .15rem; }
.hdr .right { text-align: right; line-height: 1.35; }
.hdr .upd { font-size: 13px; font-weight: 600; color: $TEXT; font-variant-numeric: tabular-nums; }
.hdr .hint { font-size: 12px; color: $MUTED; cursor: help; border-bottom: 1px dotted $DIM; }
.dot { width: .5rem; height: .5rem; border-radius: 50%; display: inline-block; margin-right: .4rem; }
.dot.live { animation: pulse 1.6s ease-out infinite; }
@keyframes pulse { 0% { box-shadow: 0 0 0 0 rgba(16,185,129,.55); } 100% { box-shadow: 0 0 0 8px rgba(16,185,129,0); } }

/* ---- thẻ nội dung: nền trắng, viền 1px, bo góc 8px */
.st-key-filterbar, .st-key-below, .st-key-alerts, .st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    background: $CARD; border: 1px solid $LINE; border-radius: 8px; }
.st-key-filterbar { padding: .7rem 1rem .5rem; }
.st-key-below { padding: .6rem 1rem 1rem; margin-top: .2rem; }
.st-key-alerts { padding: 1rem 1.1rem .8rem; margin-top: .2rem; }
.alr-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.2rem; }
@media (max-width: 1000px) { .alr-grid { grid-template-columns: 1fr; } }
.alr-h { display: flex; align-items: center; gap: .5rem; font-size: 14px; color: $TEXT; }
.alr-h b { font-weight: 600; }
.alr-n { margin-left: auto; font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; }
.alr-dot { width: .55rem; height: .55rem; border-radius: 50%; display: inline-block; }
.alr-basis { font-size: 12px; color: $MUTED; margin: .1rem 0 .4rem; padding-bottom: .4rem; border-bottom: 1px solid $LINE; }
table.alr-t td { padding: .32rem .4rem; }
table.alr-t td.why { white-space: normal; color: $SUB; font-weight: 400; font-size: 12px; }
.hdr .goal { font-size: 16px; font-weight: 400; color: $SUB; margin-top: .45rem; max-width: min(920px, 62vw); line-height: 1.55; }
.hdr .goal div + div { margin-top: .2rem; }
.hdr .goal b { color: $TEXT; font-weight: 600; }
.hl { color: $ACCENT; font-style: normal; font-weight: 600; }
.pos { padding: .45rem 0 .35rem; }
.pos-l { display: flex; justify-content: space-between; font-size: 13px; color: $SUB; }
.pos-v { font-weight: 700; font-family: $MONO; font-variant-numeric: tabular-nums; }
.pos-trk { height: 5px; border-radius: 3px; background: $GRID; overflow: hidden; margin: .3rem 0 .2rem; }
.pos-trk i { display: block; height: 100%; border-radius: 3px; }
.pos-n { font-size: 12px; color: $MUTED; }
.pos-n b { color: $TEXT; font-family: $MONO; }
/* tab Dự báo: chữ to hơn, các dòng ghi chú cách nhau (Streamlit kéo các khối sát lại bằng lề âm) */
.note.fc { font-size: 14px; padding-bottom: 1.1rem; }
table.rank.fc { font-size: 15px; }
table.rank.fc th { font-size: 14px; }
table.rank.cmp { font-size: 17px; }
table.rank.cmp td, table.rank.cmp th { text-align: right; padding: .7rem .8rem; font-size: 17px; }
table.rank.cmp td.t, table.rank.cmp th.t { text-align: left; color: $SUB; font-size: 16px; }
table.rank.cmp th { color: $STRONG; font-weight: 700; }
.eyebrow { display: inline-flex; align-items: center; gap: .45rem; font-size: 12px; font-weight: 500; color: $SUB;
    padding: .18rem .65rem; border: 1px solid $LINE; border-radius: 999px; margin-bottom: .45rem; background: $CARD; }
.eyebrow i { width: 6px; height: 6px; border-radius: 50%; background: $ACCENT; display: inline-block; }
.st-key-cols3 [data-testid="stHorizontalBlock"] { gap: .8rem; align-items: stretch; }
.st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { padding: 1rem 1.1rem; min-width: 0; }
[class*="st-key-panel_"] { padding: .2rem 0 .4rem; }

/* ---- tiêu đề thẻ khối */
.sec { font-size: 14px; font-weight: 600; color: $TEXT; padding: 0 0 .45rem; margin: 1.1rem 0 .45rem;
    border-bottom: 1px solid $LINE; display: flex; justify-content: space-between; align-items: baseline; gap: .6rem; }
.sec.first { margin-top: 0; }
.sec b { color: $TEXT; font-weight: 600; font-size: 14px; }
.sec span { font-size: 12px; font-weight: 400; color: $MUTED; text-align: right; }

/* ---- cột trái: chỉ số tổng quan */
.ind { padding: .6rem 0 .1rem; }
.ind .l { display: block; font-size: 12px; font-weight: 400; color: $SUB; margin-bottom: .1rem; }
.ind .v { display: block; font-size: 22px; font-weight: 700; color: $STRONG; line-height: 1.25; white-space: nowrap; }
.ind .v small { font-size: 12px; font-weight: 400; color: $MUTED; margin-left: .3rem; }
.ind .v .g { color: $UP; } .ind .v .r { color: $DOWN; } .ind .v .y { color: $REF; } .ind .v .n { color: $MUTED; }
.ind-note { font-size: 12px; font-weight: 400; color: $MUTED; padding-bottom: .5rem; border-bottom: 1px solid $LINE; }
.tbar { display: flex; height: 4px; border-radius: 2px; overflow: hidden; background: $GRID; margin: .3rem 0 .15rem; }
.tbar i { display: block; height: 100%; }

/* ---- cột giữa: bảng xếp hạng */
table.rank { width: 100%; border-collapse: collapse; font-size: 13px; font-weight: 500; color: $TEXT; }
table.rank th { font-size: 12px; font-weight: 600; color: $SUB; text-align: right; padding: .45rem .5rem;
    border-bottom: 1px solid $LINE; white-space: nowrap; }
table.rank td { padding: .42rem .5rem; text-align: right; border-bottom: 1px solid $GRID; white-space: nowrap; }
table.rank th.t, table.rank td.t { text-align: left; }
table.rank td.sym { font-weight: 700; color: $STRONG; }
table.rank td.rk { color: $MUTED; font-weight: 400; width: 2rem; }
table.rank tbody tr { transition: background .12s; }
table.rank tbody tr:hover td { background: $HOVER; }
table.rank td.cost { width: 38%; }
.cb { display: flex; align-items: center; gap: .6rem; justify-content: flex-end; }
.cb .trk { flex: 1; height: 6px; border-radius: 3px; background: $GRID; overflow: hidden; min-width: 60px; }
.cb .trk i { display: block; height: 100%; border-radius: 3px; }
.cb .trk i.part { background: repeating-linear-gradient(90deg, $WARN 0 5px, transparent 5px 8px) !important; opacity: .85; }
.cb .n { min-width: 3.6rem; text-align: right; font-weight: 600; }

/* ---- cột phải: mã đang xem */
.quote { display: flex; align-items: flex-end; justify-content: space-between; gap: .6rem; flex-wrap: wrap; margin-top: .2rem; }
.quote .sym { font-size: 20px; font-weight: 700; color: $STRONG; line-height: 1.15; }
.quote .exch { font-size: 12px; font-weight: 400; color: $MUTED; margin-left: .4rem; }
.quote .px { font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.15; text-align: right; }
.quote .chg { font-size: 13px; font-weight: 500; font-variant-numeric: tabular-nums; text-align: right; }
.rng { position: relative; height: 22px; margin: .8rem 0 .15rem; }
.rng .trk { position: absolute; left: 0; right: 0; top: 9px; height: 4px; border-radius: 2px; background: $GRID; }
.rng .seg { position: absolute; top: 9px; height: 4px; border-radius: 2px; background: $ACCENT; opacity: .55; }
.rng .tick { position: absolute; top: 4px; width: 2px; height: 14px; background: $REF; border-radius: 1px; transform: translateX(-1px); }
.rng .dot2 { position: absolute; top: 4px; width: 14px; height: 14px; border-radius: 50%; border: 2px solid $CARD;
    transform: translateX(-7px); box-shadow: 0 0 0 1px $LINE; }
.rl { position: relative; height: 2.4rem; font-size: 12px; color: $MUTED; }
.rl > span { position: absolute; top: 0; line-height: 1.3; white-space: nowrap; }
.rl b { font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; }
.rl .a { left: 0; } .rl .c { right: 0; text-align: right; } .rl .b { transform: translateX(-50%); text-align: center; }
.rsub { font-size: 12px; color: $MUTED; display: flex; justify-content: space-between; padding-bottom: .4rem; }
.rsub b { color: $TEXT; font-weight: 600; font-variant-numeric: tabular-nums; }
.kv { display: flex; justify-content: space-between; gap: .8rem; padding: .32rem 0; border-bottom: 1px solid $GRID; font-size: 13px; font-weight: 500; }
.kv:last-child { border-bottom: none; }
.kv .l { color: $SUB; font-weight: 400; }
.kv .v { font-weight: 600; color: $TEXT; font-variant-numeric: tabular-nums; text-align: right; }

/* ---- sổ lệnh 3 mức: đủ 3 cột, không cắt chữ */
table.book { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 13px; font-weight: 500; font-variant-numeric: tabular-nums; }
table.book th { font-size: 12px; font-weight: 600; color: $SUB; text-align: right; padding: .3rem .5rem; border-bottom: 1px solid $LINE; }
table.book th:first-child, table.book td:first-child { text-align: left; width: 28%; }
table.book th:nth-child(2), table.book td:nth-child(2) { width: 32%; }
table.book td { padding: .34rem .5rem; text-align: right; color: $TEXT; white-space: nowrap; }
table.book td.lv { font-size: 12px; font-weight: 400; color: $SUB; }
table.book tr.ask td.vol { background: linear-gradient(to left, color-mix(in srgb, $DOWN 16%, transparent) var(--w), transparent var(--w)); }
table.book tr.bid td.vol { background: linear-gradient(to left, color-mix(in srgb, $UP 16%, transparent) var(--w), transparent var(--w)); }
table.book tr.mid td { text-align: center; font-size: 12px; font-weight: 400; color: $MUTED;
    border-top: 1px solid $LINE; border-bottom: 1px solid $LINE; padding: .38rem; white-space: normal; }
table.book tr.mid b { color: $TEXT; font-weight: 600; }

/* ---- kết luận cho mã đang xem */
.answer { border: 1px solid $LINE; border-left: 3px solid $ACCENT; border-radius: 8px; background: $FIELD;
    padding: .65rem .85rem; margin: .8rem 0 .3rem; }
.answer .q { font-size: 12px; font-weight: 400; color: $SUB; }
.answer .a { font-size: 22px; font-weight: 700; color: $STRONG; line-height: 1.25; }
.answer .a span { font-size: 13px; font-weight: 500; color: $MUTED; }
.answer.bad { background: $BADBG; border-color: color-mix(in srgb, $DOWN 28%, transparent); border-left: 3px solid $DOWN; }
.answer.bad .a { color: $DOWN; }
.note { color: $MUTED; font-size: 12px; font-weight: 400; line-height: 1.5; }
.legend { display: flex; gap: .9rem; flex-wrap: wrap; font-size: 12px; color: $MUTED; margin-top: .5rem; }
.legend i { display: inline-block; width: .65rem; height: .65rem; border-radius: 2px; margin-right: .35rem; vertical-align: -1px; }
.legend i.dash { background: repeating-linear-gradient(90deg, $WARN 0 3px, transparent 3px 5px); }
.badge { display: inline-block; padding: .08rem .45rem; border-radius: 4px; font-size: 12px; font-weight: 600; }
.empty { border: 1px dashed $LINE; border-radius: 8px; padding: 1.6rem; text-align: center; color: $MUTED; }
.empty b { color: $STRONG; font-size: 14px; }
.check { display: flex; gap: .65rem; align-items: baseline; padding: .4rem 0; border-bottom: 1px solid $LINE; font-size: 13px; font-weight: 500; }
.check:last-child { border-bottom: none; }

/* ---- thẻ KPI (các tab): vạch màu bên trái */
.kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 1rem; }
@media (max-width: 1100px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.kpi { border-left: 3px solid var(--c, $ACCENT); padding: .1rem 0 .1rem .75rem; }
.kpi .k { font-size: 12px; font-weight: 600; color: $SUB; }
.kpi .v { font-size: 22px; font-weight: 700; color: $STRONG; line-height: 1.25; }
.kpi .v small { font-size: 12px; font-weight: 400; color: $MUTED; margin-left: .25rem; }
.kpi .n { font-size: 12px; font-weight: 400; color: $MUTED; }

/* ---- thành phần Streamlit */
[data-testid="stWidgetLabel"] p { font-size: 12px !important; font-weight: 600; color: $SUB !important; }
div[data-baseweb="select"] > div, .stTextInput input { background: $FIELD !important; border-color: $LINE !important;
    border-radius: 6px !important; min-height: 2.1rem; color: $TEXT; font-size: 13px; }
.stTabs [data-baseweb="tab-list"] { gap: .2rem; border-bottom: 1px solid $LINE; }
.stTabs [data-baseweb="tab"] { font-weight: 600; font-size: 13px; padding: .4rem .8rem; color: $MUTED; }
.stTabs [aria-selected="true"] { color: $STRONG; }
[data-testid="stDataFrame"] { border: 1px solid $LINE; border-radius: 6px; overflow: hidden; }
[data-testid="stExpander"] { border: none !important; border-top: 1px solid $LINE !important; border-radius: 0; background: transparent; }
[data-testid="stExpander"] summary { padding-left: 0; font-size: 13px; }
[data-testid="stAlert"] { border-radius: 6px; }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; animation: none !important; } }
</style>
""")


# Lớp trang trí "Cinnabar" chỉ cho giao diện tối: quầng sáng đỏ son trên nền, thẻ có vệt sáng ở mép trên,
# số liệu cảnh báo phát sáng nhẹ. Màu dữ liệu (tăng/giảm, tham chiếu, trần/sàn) giữ nguyên để không đổi nghĩa.
_CINNABAR = Template("""
<style>
[data-testid="stAppViewContainer"] {
    background:
      radial-gradient(ellipse 70% 38% at 50% -6%, rgba(255,72,50,.20), transparent 70%),
      radial-gradient(ellipse 40% 30% at 92% 18%, rgba(170,28,18,.14), transparent 70%),
      radial-gradient(ellipse 45% 35% at 4% 60%, rgba(140,20,14,.10), transparent 70%),
      $BG;
    background-attachment: fixed; }
.st-key-filterbar, .st-key-below, .st-key-alerts, .st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    position: relative; border-radius: 16px; border: 1px solid rgba(255,255,255,.065);
    background: linear-gradient(180deg, rgba(255,86,64,.075), rgba(255,86,64,0) 120px), rgba(17,11,11,.84);
    box-shadow: inset 0 1px 0 rgba(255,140,120,.10), 0 24px 60px -36px rgba(255,60,40,.45); }
.st-key-filterbar::before, .st-key-below::before, .st-key-alerts::before,
.st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]::before,
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]::before {
    content: ""; position: absolute; top: -1px; left: 18%; right: 18%; height: 1px; pointer-events: none;
    background: linear-gradient(90deg, transparent, rgba(255,90,71,.9), transparent); }
.hdr .name { font-size: clamp(32px, 3.1vw, 48px); font-weight: 800; letter-spacing: -.035em; line-height: 1.04;
    margin: .1rem 0 .3rem; }
.hdr .sub { font-size: 13px; }

/* ---- chuyển động (tắt hết khi người xem bật "giảm chuyển động" trong hệ điều hành) */
/* khói đỏ son trôi chậm phía sau: chỉ dùng transform/opacity nên nhẹ máy */
[data-testid="stAppViewContainer"]::before, [data-testid="stAppViewContainer"]::after {
    content: ""; position: fixed; z-index: 0; pointer-events: none; border-radius: 50%; filter: blur(60px);
    will-change: transform, opacity; }
[data-testid="stAppViewContainer"]::before {
    width: 60vw; height: 42vh; left: 20vw; top: -14vh;
    background: radial-gradient(closest-side, rgba(255,70,48,.30), rgba(255,70,48,0));
    animation: smoke1 22s ease-in-out infinite alternate; }
[data-testid="stAppViewContainer"]::after {
    width: 46vw; height: 50vh; right: -12vw; top: 30vh;
    background: radial-gradient(closest-side, rgba(170,24,16,.26), rgba(170,24,16,0));
    animation: smoke2 28s ease-in-out infinite alternate; }
@keyframes smoke1 { 0% { transform: translate(-6vw, 0) scale(1); opacity: .75; }
                    50% { transform: translate(4vw, 3vh) scale(1.15); opacity: 1; }
                    100% { transform: translate(8vw, -2vh) scale(.95); opacity: .7; } }
@keyframes smoke2 { 0% { transform: translate(0, 0) scale(1); opacity: .6; }
                    100% { transform: translate(-22vw, -10vh) scale(1.2); opacity: .95; } }
[data-testid="stMain"], .block-container { position: relative; z-index: 1; }

/* vệt sáng chạy dọc mép trên mỗi thẻ */
.st-key-filterbar::before, .st-key-below::before, .st-key-alerts::before,
.st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]::before,
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]::before {
    left: 0; right: 0; background: linear-gradient(90deg, transparent 0%, transparent 35%, rgba(255,110,90,.95) 50%,
    transparent 65%, transparent 100%); background-size: 250% 100%; animation: trail 7s linear infinite; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(2)::before { animation-delay: -2.3s; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(3)::before { animation-delay: -4.6s; }
.st-key-alerts::before { animation-delay: -1.2s; } .st-key-below::before { animation-delay: -3.5s; }
@keyframes trail { 0% { background-position: 100% 0; } 100% { background-position: -150% 0; } }

/* thẻ hiện lên nhẹ khi mở trang */
.st-key-filterbar, .st-key-alerts, .st-key-below, .st-key-cols3 [data-testid="stColumn"] {
    animation: rise .7s cubic-bezier(.2,.7,.2,1) both; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(2) { animation-delay: .08s; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(3) { animation-delay: .16s; }
.st-key-alerts { animation-delay: .22s; } .st-key-below { animation-delay: .28s; }
@keyframes rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }

/* thanh chi phí trong bảng xếp hạng chạy ra từ trái */
.cb .trk i { transform-origin: left center; animation: grow .9s cubic-bezier(.2,.7,.2,1) both; }
@keyframes grow { from { transform: scaleX(0); } to { transform: scaleX(1); } }

/* từ khóa đỏ son lấp lánh; chấm đỏ và số cảnh báo "thở" */
.hl { background: linear-gradient(90deg, $ACCENT 0%, #FFB4A6 45%, $ACCENT 60%, $ACCENT 100%);
    background-size: 220% 100%; -webkit-background-clip: text; background-clip: text; color: transparent;
    animation: shimmer 5s ease-in-out infinite; }
@keyframes shimmer { 0%, 100% { background-position: 100% 0; } 50% { background-position: 0 0; } }
.eyebrow i { animation: breathe 2.4s ease-in-out infinite; }
@keyframes breathe { 0%, 100% { opacity: 1; filter: drop-shadow(0 0 0 transparent); }
                     50% { opacity: .82; filter: drop-shadow(0 0 6px currentColor); } }
.answer.bad { animation: alarm 2.8s ease-in-out infinite; }
@keyframes alarm { 0%, 100% { box-shadow: 0 0 0 0 rgba(240,68,82,0); }
                   50% { box-shadow: 0 0 22px -4px rgba(240,68,82,.45); } }
.eyebrow { border-color: rgba(255,90,71,.35); background: rgba(255,90,71,.08); }
.eyebrow i { box-shadow: 0 0 8px $ACCENT; }
.dot.live { box-shadow: 0 0 10px $UP; }
.sec { border-bottom-color: rgba(255,255,255,.06); }
.stTabs [aria-selected="true"] { color: $STRONG; }
.stTabs [data-baseweb="tab-highlight"] { background: $ACCENT; box-shadow: 0 0 12px $ACCENT; }
table.rank tbody tr:hover td { background: rgba(255,90,71,.06); }
.answer { background: rgba(255,255,255,.02); }
</style>
""")


# Hiệu ứng cho giao diện sáng: cùng kiểu chuyển động với bản tối nhưng tông xanh dương, nhẹ nhàng hơn.
_LIGHT_FX = Template("""
<style>
[data-testid="stMain"], .block-container { position: relative; z-index: 1; }
.st-key-filterbar, .st-key-below, .st-key-alerts, .st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    position: relative; border-radius: 14px; background: rgba(255,255,255,.88);
    box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 18px 40px -28px rgba(37,99,235,.35); }
/* vệt sáng xanh chạy dọc mép trên mỗi thẻ */
.st-key-filterbar::before, .st-key-below::before, .st-key-alerts::before,
.st-key-cols3 > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]::before,
.st-key-cols3 > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]::before {
    content: ""; position: absolute; top: -1px; left: 0; right: 0; height: 2px; pointer-events: none;
    border-radius: 2px; background: linear-gradient(90deg, transparent 0%, transparent 35%, rgba(37,99,235,.85) 50%,
    transparent 65%, transparent 100%); background-size: 250% 100%; animation: trail 7s linear infinite; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(2)::before { animation-delay: -2.3s; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(3)::before { animation-delay: -4.6s; }
.st-key-alerts::before { animation-delay: -1.2s; } .st-key-below::before { animation-delay: -3.5s; }
@keyframes trail { 0% { background-position: 100% 0; } 100% { background-position: -150% 0; } }
/* thẻ hiện lên lần lượt khi mở trang */
.st-key-filterbar, .st-key-alerts, .st-key-below, .st-key-cols3 [data-testid="stColumn"] {
    animation: rise .7s cubic-bezier(.2,.7,.2,1) both; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(2) { animation-delay: .08s; }
.st-key-cols3 [data-testid="stColumn"]:nth-child(3) { animation-delay: .16s; }
.st-key-alerts { animation-delay: .22s; } .st-key-below { animation-delay: .28s; }
@keyframes rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
/* thanh chi phí chạy ra từ trái; chấm nhãn đầu trang "thở"; thẻ "Không đo được" phát sáng đỏ nhẹ */
.cb .trk i { transform-origin: left center; animation: grow .9s cubic-bezier(.2,.7,.2,1) both; }
@keyframes grow { from { transform: scaleX(0); } to { transform: scaleX(1); } }
.eyebrow i { animation: breathe 2.4s ease-in-out infinite; box-shadow: 0 0 8px $ACCENT; }
@keyframes breathe { 0%, 100% { opacity: 1; } 50% { opacity: .55; } }
.answer.bad { animation: alarm 2.8s ease-in-out infinite; }
@keyframes alarm { 0%, 100% { box-shadow: 0 0 0 0 rgba(239,68,68,0); } 50% { box-shadow: 0 0 20px -4px rgba(239,68,68,.35); } }
/* từ khóa xanh lấp lánh nhẹ */
.hl { background: linear-gradient(90deg, $ACCENT 0%, #93C5FD 45%, $ACCENT 60%, $ACCENT 100%);
    background-size: 220% 100%; -webkit-background-clip: text; background-clip: text; color: transparent;
    animation: shimmer 5s ease-in-out infinite; }
@keyframes shimmer { 0%, 100% { background-position: 100% 0; } 50% { background-position: 0 0; } }
</style>
""")


def css() -> str:
    base = _CSS.safe_substitute(FONT=FONT, MONO=MONO, **PALETTES[MODE])
    fx = _CINNABAR if MODE == "dark" else _LIGHT_FX
    return base + fx.safe_substitute(**PALETTES[MODE])


def price_color(p: float, ref: float, ceil: float, floor: float) -> str:
    """Màu giá theo chuẩn bảng giá Việt Nam."""
    if not (p and p > 0) or not (ref and ref > 0):
        return TEXT
    if ceil and p >= ceil:
        return CEIL
    if floor and p <= floor:
        return FLOOR
    if p > ref:
        return UP
    if p < ref:
        return DOWN
    return REF


def badge(text: str, color: str) -> str:
    return f'<span class="badge" style="background:color-mix(in srgb, {color} 16%, transparent);color:{color}">{text}</span>'


def kpi(label: str, value: str, note: str = "", color: str | None = None) -> str:
    return (f'<div class="kpi" style="--c:{color or ACCENT}"><div class="k">{label}</div>'
            f'<div class="v">{value}</div><div class="n">{note}</div></div>')


def plot_layout(fig, height: int):
    fig.update_layout(height=height, margin=dict(l=4, r=8, t=6, b=4), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT, color=TEXT, size=12),
                      hoverlabel=dict(bgcolor=CARD, font=dict(family=FONT, color=TEXT), bordercolor=LINE),
                      showlegend=False)
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor=LINE, tickfont=dict(family=MONO, color=MUTED, size=11))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=LINE, tickfont=dict(family=MONO, color=MUTED, size=11))
    return fig
