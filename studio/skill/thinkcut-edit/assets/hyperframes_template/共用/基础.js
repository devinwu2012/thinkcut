// HyperFrames 镜头共用脚本：按 出片.py 填好的 window.THINKCUT 摆好画面区，并提供卡点换算。
// window.THINKCUT = { shot, a, b, dur, fps, W, H, k, card:[x,y,w,h], anchors:{卡点名: 成片秒}, transparent }
//   a/b：这个镜头在成片里的起止秒；dur：镜头时长；k：设计稿像素到出片像素的倍数（4K=2，预览=1）；card：画面区在整帧里的位置（出片像素）
(function () {
  const D = window.THINKCUT;
  if (!D) throw new Error("没有 window.THINKCUT：镜头文件要用 出片.py 生成 index.html 后再出片或预览，不能直接打开");
  const [x, y, w, h] = D.card;
  const stage = document.getElementById("stage"), design = document.getElementById("design");
  Object.assign(stage.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
  Object.assign(design.style, { width: w / D.k + "px", height: h / D.k + "px", transform: "scale(" + D.k + ")" });
  if (D.transparent) document.getElementById("root").classList.add("transparent");
  D.designW = w / D.k; D.designH = h / D.k;      // 设计稿上画面区的宽高，排版时可以用
  // 卡点名 → 这个镜头里的第几秒。卡点不存在、不在这个镜头的起止里（加上 offset 后也算）直接报错，不悄悄当 0、不悄悄截掉。
  D.at = function (name, offset) {
    if (!(name in D.anchors)) throw new Error("分镜.json 里没有卡点「" + name + "」");
    const t = D.anchors[name] - D.a + (offset || 0);
    if (t < 0 || t > D.dur) throw new Error("卡点「" + name + "」在成片 " + D.anchors[name] + " 秒" + (offset ? "（加 " + offset + " 秒）" : "") +
      "，不在镜头 " + D.shot + " 的起止 " + D.a + "–" + D.b + " 秒里：改卡点或镜头起止，不要用别的镜头的卡点");
    return t;
  };
  // 把时间轴补到镜头结尾（不然 HyperFrames 认为片子在最后一个动作处就结束）。动作排到镜头结尾以后（超过 1 帧）直接报错，不悄悄截掉。
  D.pad = function (tl) {
    if (tl.duration() > D.dur + 1 / D.fps) throw new Error("镜头 " + D.shot + " 的时间轴排到第 " + tl.duration().toFixed(3) + " 秒，镜头只有 " +
      D.dur.toFixed(3) + " 秒（成片 " + D.a + "–" + D.b + " 秒）：结尾的动作会被截掉，把动作挪进镜头里或改镜头起止");
    tl.set({}, {}, D.dur); return tl;
  };
  // 可选标注。leader:false 只放文字。track 是镜头内按时间递增的 [秒,x,y]，坐标为设计稿像素。
  // 默认保持旧样式，盖实拍区间隐藏。
  D.covered = D.covered || [];
  D.label = function (tl, o) {
    const up = o.up == null ? 120 : o.up, from = o.from ?? 0, to = o.to == null ? D.dur : o.to;
    if (![from,to,o.x,o.y,up].every(Number.isFinite) || from < 0 || to <= from || to > D.dur + 1 / D.fps)
      throw new Error("标签「" + o.text + "」位置或时间越界，from 要早于 to");
    const fade = Math.min(1, (to - from) / 1.4);
    const track = o.track || [];
    track.forEach((p,i) => {
      if (!Array.isArray(p) || p.length !== 3 || !p.every(Number.isFinite) ||
          p[0] < from || p[0] > to || (i && p[0] <= track[i-1][0]))
        throw new Error("标注轨迹时间或坐标错误：" + o.text);
    });
    const mk = (cls) => { const e = document.createElement("div"); e.className = cls; return e; };
    const g = mk("brand-label"), ring = mk("ring"), line = mk("line"), text = mk("text");
    Object.assign(g.style, { left: o.x + "px", top: o.y + "px" }); line.style.height = Math.max(0, up - 13) + "px";
    text.style.bottom = up + 6 + "px"; text.textContent = o.text;
    if (o.leader !== false) { g.appendChild(ring); g.appendChild(line); }
    g.appendChild(text); (o.parent || design).appendChild(g);
    track.forEach(([t,x,y],i) => {
      const at = i ? track[i-1][0] : from;
      const pos = { x:x-o.x, y:y-o.y };
      if (t === at) tl.set(g, pos, t);
      else tl.to(g, { ...pos, duration:t-at, ease:"none" }, at);
    });
    tl.fromTo(g, { opacity: 0 }, { opacity: 1, duration: 0.4 * fade, ease: "power2.out" }, from);
    tl.to(g, { opacity: 0, duration: 0.3 * fade, ease: "power2.in" }, to - 0.3 * fade);
    D.covered.forEach(([c0, c1]) => {
      if (c1 <= from || c0 >= to) return;
      tl.set(g, { visibility: "hidden" }, Math.max(c0, from));
      if (c1 < to) tl.set(g, { visibility: "visible" }, c1);
    });
    return g;
  };
  window.__timelines = window.__timelines || {};
})();
