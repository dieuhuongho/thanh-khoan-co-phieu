"""Nền động hình địa cầu vẽ bằng canvas và nút đổi giao diện sáng/tối."""
from __future__ import annotations

import json

import streamlit.components.v1 as components

_GLOBE_JS = r"""
(function () {
  const doc = document;
  if (doc.getElementById('bg-globe')) return;            // chỉ tạo một lần
  const host = doc.querySelector('[data-testid="stAppViewContainer"]') || doc.body;
  const cv = doc.createElement('canvas');
  cv.id = 'bg-globe';
  cv.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;z-index:0;pointer-events:none;';
  host.prepend(cv);
  const ctx = cv.getContext('2d');
  const C = __COLOR__;                                     // [r, g, b] màu chính
  const CITY = __CITY__;                                   // màu "đèn thành phố"
  const DISK = __DISK__;                                   // màu nền đĩa cầu (che lưới phía sau)
  const LIGHT = __LIGHT__;                                 // giao diện sáng: quầng mờ hơn
  const rgba = (a) => `rgba(${C[0]},${C[1]},${C[2]},${a})`;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // điểm phân bố đều trên mặt cầu (xoắn Fibonacci); 1/9 số điểm sáng hơn như "đèn thành phố"
  const N = 2600, P = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {
    const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = golden * i;
    P.push([Math.cos(th) * r, y, Math.sin(th) * r, (i % 9 === 0) ? 1 : 0]);
  }
  let W = 0, H = 0, dpr = 1, R = 0, cx = 0, cy = 0;
  function size() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth; H = window.innerHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    R = Math.max(W * 0.46, H * 0.62); cx = W / 2; cy = H + R * 0.3;   // chỏm cầu nhô lên như đường chân trời
  }
  size(); window.addEventListener('resize', size);

  const tilt = 0.42, ct = Math.cos(tilt), st = Math.sin(tilt);
  function proj(x, y, z, a) {                              // xoay quanh trục Y rồi nghiêng về phía người xem
    const ca = Math.cos(a), sa = Math.sin(a);
    const x1 = x * ca + z * sa, z1 = -x * sa + z * ca;
    const y2 = y * ct - z1 * st, z2 = y * st + z1 * ct;
    return [cx + R * x1, cy - R * y2, z2];
  }
  function slerp(a, b, t) {
    const d = Math.acos(Math.max(-1, Math.min(1, a[0]*b[0] + a[1]*b[1] + a[2]*b[2])));
    if (d < 1e-6) return a.slice(0, 3);
    const s1 = Math.sin((1 - t) * d) / Math.sin(d), s2 = Math.sin(t * d) / Math.sin(d);
    return [a[0]*s1 + b[0]*s2, a[1]*s1 + b[1]*s2, a[2]*s1 + b[2]*s2];
  }
  const arcs = [];
  function newArc() {
    const a = P[(Math.random() * N) | 0], b = P[(Math.random() * N) | 0];
    return {a, b, t: 0, v: 0.004 + Math.random() * 0.004};
  }
  for (let i = 0; i < 7; i++) { const k = newArc(); k.t = Math.random(); arcs.push(k); }

  function frame(time) {
    const ang = (time || 0) * 0.00004;                     // ~1 vòng / 2,6 phút
    ctx.clearRect(0, 0, W, H);
    // quầng sáng khí quyển quanh rìa cầu
    const g = ctx.createRadialGradient(cx, cy, R * 0.9, cx, cy, R * 1.18);
    g.addColorStop(0, rgba(0)); g.addColorStop(0.35, rgba(LIGHT ? 0.12 : 0.22)); g.addColorStop(1, rgba(0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R * 1.18, 0, Math.PI * 2); ctx.fill();
    // đĩa cầu tối để che phần lưới phía sau
    const disk = ctx.createRadialGradient(cx, cy - R * 0.6, R * 0.1, cx, cy, R);
    disk.addColorStop(0, rgba(LIGHT ? 0.05 : 0.10));
    disk.addColorStop(1, `rgba(${DISK[0]},${DISK[1]},${DISK[2]},0.9)`);
    ctx.fillStyle = disk; ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.fill();
    // lưới kinh tuyến + vĩ tuyến mờ
    ctx.lineWidth = 0.7;
    const line = (fn) => {
      ctx.beginPath(); let started = false;
      for (let k = 0; k <= 60; k++) {
        const p = fn(k / 60);
        if (p[2] > 0) { started ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]); started = true; }
        else started = false;
      }
      ctx.stroke();
    };
    ctx.strokeStyle = rgba(0.10);
    for (let m = 0; m < 24; m++) {
      const lon = (m / 24) * Math.PI * 2;
      line((u) => { const lat = -Math.PI / 2 + u * Math.PI;
        return proj(Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon), ang); });
    }
    for (let l = 1; l < 12; l++) {
      const lat = -Math.PI / 2 + (l / 12) * Math.PI;
      line((u) => { const lon = u * Math.PI * 2;
        return proj(Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon), ang); });
    }
    // viền cầu sáng mảnh
    ctx.strokeStyle = rgba(0.55); ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
    // các chấm: càng hướng về người xem càng sáng
    for (let i = 0; i < N; i++) {
      const q = P[i], p = proj(q[0], q[1], q[2], ang);
      if (p[2] <= 0.02 || p[1] > H + 4) continue;
      const a = Math.pow(p[2], 0.9);
      if (q[3]) { ctx.fillStyle = `rgba(${CITY[0]},${CITY[1]},${CITY[2]},${0.45 + 0.55 * a})`;
                  ctx.fillRect(p[0] - 1.4, p[1] - 1.4, 2.8, 2.8); }
      else { ctx.fillStyle = rgba((LIGHT ? 0.14 : 0.22) + (LIGHT ? 0.45 : 0.6) * a); ctx.fillRect(p[0] - 1, p[1] - 1, 2, 2); }
    }
    // cung sáng giữa hai điểm, có đầu sáng chạy dọc cung
    for (let j = 0; j < arcs.length; j++) {
      const k = arcs[j];
      if (!reduce) k.t += k.v;
      if (k.t > 1.35) { arcs[j] = newArc(); continue; }
      ctx.beginPath(); let started = false, head = null;
      const end = Math.min(k.t, 1);
      for (let s = 0; s <= 40; s++) {
        const u = (s / 40) * end, w = slerp(k.a, k.b, u), lift = 1 + 0.18 * Math.sin(Math.PI * u);
        const p = proj(w[0] * lift, w[1] * lift, w[2] * lift, ang);
        if (p[2] > -0.05) { started ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]); started = true; head = p; }
        else started = false;
      }
      const fade = k.t > 1 ? Math.max(0, 1 - (k.t - 1) / 0.35) : 1;
      ctx.strokeStyle = rgba(0.38 * fade); ctx.lineWidth = 1; ctx.stroke();
      if (head && k.t <= 1) {
        const hg = ctx.createRadialGradient(head[0], head[1], 0, head[0], head[1], 9);
        hg.addColorStop(0, `rgba(${CITY[0]},${CITY[1]},${CITY[2]},0.95)`); hg.addColorStop(0.3, rgba(0.6));
        hg.addColorStop(1, rgba(0));
        ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(head[0], head[1], 9, 0, Math.PI * 2); ctx.fill();
      }
    }
  }
  if (reduce) { frame(0); window.addEventListener('resize', () => frame(0)); return; }
  let last = 0;
  function loop(t) {
    requestAnimationFrame(loop);
    if (doc.hidden || t - last < 33) return;               // ~30 khung hình/giây, dừng khi tab ẩn
    last = t; frame(t);
  }
  requestAnimationFrame(loop);
})();
"""


def set_theme(target: str | None = None) -> None:
    """Đổi giao diện Streamlit ('Dark' | 'Light') rồi tải lại trang."""
    want = json.dumps(target)
    components.html(
        "<script>(function(){try{const w=window.parent, ls=w.localStorage;"
        "const key=Object.keys(ls).find(k=>k.startsWith('stActiveTheme-'))||('stActiveTheme-'+w.location.pathname+'-v2');"
        "const cur=JSON.parse(ls.getItem(key)||'\"System\"');"
        f"const target={want};"
        "const want=target||(cur==='System'?'Dark':null);"
        "if(want&&want!==cur){ls.setItem(key,JSON.stringify(want));w.location.reload();}"
        "}catch(e){}})();</script>", height=0)


GLOBE_STYLES = {
    # giao diện tối "Cinnabar": đỏ son trên nền đen
    "dark": dict(color=[255, 90, 71], city=[255, 200, 185], disk=[8, 5, 5], light=False),
    # giao diện sáng: xanh dương trên nền xám rất nhạt
    "light": dict(color=[37, 99, 235], city=[29, 78, 216], disk=[248, 250, 252], light=True),
}


def inject_globe(mode: str = "dark") -> None:
    """Chèn nền địa cầu động vào trang chính (gọi một lần ở đầu dashboard), màu theo giao diện."""
    s = GLOBE_STYLES.get(mode, GLOBE_STYLES["dark"])
    code = (_GLOBE_JS.replace("__COLOR__", json.dumps(s["color"])).replace("__CITY__", json.dumps(s["city"]))
            .replace("__DISK__", json.dumps(s["disk"])).replace("__LIGHT__", json.dumps(s["light"])))
    components.html(
        "<script>(function(){const d=window.parent.document;if(d.getElementById('bg-globe'))return;"
        f"const s=d.createElement('script');s.textContent={json.dumps(code)};d.body.appendChild(s);}})();</script>",
        height=0)
