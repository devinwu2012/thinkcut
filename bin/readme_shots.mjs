// README 截图的浏览器那一半：无头 Chrome（DevTools 协议，不装别的包），按 bin/readme_shots.py 给的清单逐张截图。
// 也出配图（job.art：本地 HTML 设计稿的路径列表，每个文件一张）。用法见 bin/readme_shots.py；单独跑：node bin/readme_shots.mjs '<JSON>'（home、bench、out、shots、themes、width、height、scale）。
// 每张截之前查页面文字：出现真实 IP 名、盘符路径、“开发版”标签就停下（不出图）。
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const { findChrome, chromeCandidates, NO_CHROME } = await import(resolve(HERE, '../studio/skill/thinkcut-edit/scripts/tools/chrome.mjs'));
const job = JSON.parse(process.argv[2] || '{}');
const W = job.width || 1440, H = job.height || 900, S = job.scale || 2;
const FORBID = new RegExp(['大' + '囍', '大' + '喜', 'da' + 'xi', '/Volumes/', '/Users/', '开发版'].join('|'), 'i');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const bench = col => job.bench + '#' + encodeURIComponent(col);

// 每张：打开哪一页、截之前做什么（在页面里跑的 JS 或 Node 这边的动作）、截完怎么收
const SHOTS = {
  'home': { url: () => job.home, ready: '!document.body.innerText.includes("正在读取项目")', wait: 3000 },
  'home-list': { url: () => job.home, ready: '!document.body.innerText.includes("正在读取项目")', before: [['click', 'button', '列表']], wait: 1200, after: [['click', 'button', '看板']] },
  'script': { url: () => bench('写稿'), wait: 2500 },
  'talk-edit': { url: () => bench('文案'), wait: 6000 },
  'animation': { url: () => bench('动画'), wait: 3500, before: [['js', 'for (const v of document.querySelectorAll("video")) if (v.duration) v.currentTime = Math.min(2.6, v.duration * 0.6)']], settle: 1200 },
  'review': { url: () => bench('审核线'), wait: 3000 },
  'cover': { url: () => bench('封面'), wait: 3000 },
  'publish': { url: () => bench('上传文案'), wait: 2500 },
  'settings': { url: () => job.home + 'settings', wait: 3000 },
  // 对话栏（2026-11-30 起）：贴一张图发出去，假 AI 在做的时候再排队一句——缩略图、输入框上方的状态、排队都在画面里；两套颜色只演一次
  'chat': { url: () => bench('封面'), wait: 2500, once: true },
  // 事项栏（0.3.12 起，替掉以前的“AI 正在做什么”小卡）：意见交给假 AI，事项只看“AI 在做”，点开那一行看每一步。
  // 会改演示数据：放最后；第二套颜色不再提交，只换颜色重截
  'things': { url: () => bench('审核线'), wait: 2500, before: [['click', 'button', '提交 AI（']], settle: 4500 },
};

const CHROME = findChrome();
if (!CHROME) { console.error(NO_CHROME + chromeCandidates().join('、')); process.exit(1); }
const port = 9800 + Math.floor(Math.random() * 150);
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), 'readme-shots-'));
const ch = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, `--window-size=${W},${H}`, '--hide-scrollbars',
  '--no-first-run', '--no-default-browser-check', '--lang=zh-CN', 'about:blank'], { stdio: 'ignore' });
let ws, id = 0; const pend = new Map(); const waiters = [];
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pend.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 600)); return r.result.value; };
const until = async (expr, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { try { if (await ev(expr)) return true; } catch { } await sleep(200); } return false; };

async function open(url) {
  await send('Page.navigate', { url: 'about:blank' }); await sleep(150);
  const loaded = new Promise(r => waiters.push(r));
  await send('Page.navigate', { url });
  await Promise.race([loaded, sleep(15000)]);
}

async function act([kind, sel, text]) {
  if (kind === 'js') { await ev(`(() => { ${sel}; return 1 })()`); }
  else if (kind === 'click') {
    const ok = await ev(`(() => { const t = ${JSON.stringify(text)}; const el = [...document.querySelectorAll(${JSON.stringify(sel)})]
      .find(e => e.offsetParent && e.textContent.trim().startsWith(t) && !e.disabled); if (el) el.click(); return !!el; })()`);
    if (!ok) throw new Error(`页面上找不到能点的“${text}”`);
  }
  await sleep(600);
}

// 对话栏那张：假 AI 换成改封面的剧本（截完换回原来的），贴图 → 发 → 排队一句
const CHAT_PLAN = { steps: [['Read', { file_path: '03_成片/封面/封面_4x3.jpg' }], ['Read', { file_path: '02_制作/封面制作/封面任务.json' }],
  ['Edit', { file_path: '02_制作/封面制作/封面任务.json' }], ['Bash', { command: 'python3 cover.py render --ratio 4x3' }]], gap: 1.2, hold: 600, final: '好了。' };
async function chatScene() {
  if (!job.paste || !existsSync(job.paste)) throw new Error('对话栏那张要一张封面图贴进去，演示项目里没找到');
  await act(['click', 'button', '对话']);
  const b64 = readFileSync(job.paste).toString('base64');
  await ev(`(() => { const s = atob(${JSON.stringify(b64)}), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    const dt = new DataTransfer(); dt.items.add(new File([u], '封面截图.jpg', { type: 'image/jpeg' }));
    document.getElementById('tcText').dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); return 1 })()`);
  if (!await until(`document.querySelector('#tcImgs .th img') && !document.querySelector('#tcImgs .pg')`)) throw new Error('对话栏贴图没传上');
  const say = async (text, btn) => { await ev(`(() => { const t = document.getElementById('tcText'); t.value = ${JSON.stringify(text)}; t.dispatchEvent(new Event('input', { bubbles: true })); document.getElementById(${JSON.stringify(btn)}).click(); return 1 })()`); };
  await say('封面这张，红箭头再往灶台那边指一点，主标题字间距收紧些', 'tcSend');
  if (!await until(`!document.getElementById('tcQ').hidden && !document.getElementById('tcLive').hidden`)) throw new Error('对话栏没进“正在做”');
  await sleep(3500);
  await say('改完把 3:4 那张也照这样出一版', 'tcQ');
  if (!await until(`!document.getElementById('tcQueue').hidden`)) throw new Error('对话栏排队没进去');
  await sleep(1500);
}

async function theme(name) {
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: name }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
}

async function capture(name, th) {
  const text = await ev('document.body.innerText');
  const bad = text.match(FORBID);
  if (bad) throw new Error(`${name}（${th}）页面上有不该公开的字：“${bad[0]}”`);
  await ev('document.activeElement && document.activeElement.blur && document.activeElement.blur(), getSelection().removeAllRanges(), 1');
  await sleep(300);
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  const f = join(job.out, `${name}-${th}.png`); writeFileSync(f, Buffer.from(r.data, 'base64')); console.log('  ' + f);
}

let code = 0;
try {
  let tgt;
  for (let k = 0; k < 60; k++) { try { tgt = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(x => x.type === 'page'); if (tgt) break; } catch { } await sleep(150); }
  if (!tgt) throw new Error('Chrome 没起来');
  ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.id && pend.has(d.id)) { const p = pend.get(d.id); pend.delete(d.id); d.error ? p.rej(new Error(d.error.message)) : p.res(d.result); }
    else if (d.method === 'Page.loadEventFired') waiters.splice(0).forEach(r => r()); };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: S, mobile: false });
  if (job.art) {        // 配图：本地 HTML 设计稿，每个文件一张，尺寸读页面里的 --w/--h
    for (const th of job.themes || ['light', 'dark']) {
      await theme(th); console.log(`${th}：`);
      for (const f of job.art) {
        await open(pathToFileURL(f).href); await ev('document.fonts.ready.then(() => 1)'); await sleep(400);
        const [w, h] = await ev('["--w","--h"].map(k => parseInt(getComputedStyle(document.documentElement).getPropertyValue(k)))');
        await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: S, mobile: false }); await sleep(500);
        const name = f.split('/').pop().replace(/\.html$/, '');
        const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
        const out = join(job.out, `${name}-${th}.png`); writeFileSync(out, Buffer.from(r.data, 'base64')); console.log('  ' + out);
      }
    }
  }
  const names = job.art ? [] : (job.shots || Object.keys(SHOTS)).filter(n => SHOTS[n]);
  const normal = names.filter(n => !SHOTS[n].once && n !== 'things');
  for (const th of normal.length ? job.themes || ['light', 'dark'] : []) {
    await theme(th); console.log(`${th}：`);
    for (const n of normal) {
      const s = SHOTS[n]; await open(s.url());
      if (s.ready) await until(s.ready);
      await sleep(s.wait || 1500);
      await ev('(document.getElementById("aiX")?.click(), 1)');      // 上一次 AI 处理完的小卡（用户点 × 就收起）
      for (const a of s.before || []) await act(a);
      await sleep(s.settle || 0);
      await capture(n, th);
      for (const a of s.after || []) await act(a);
    }
  }
  if (names.includes('chat')) {
    const s = SHOTS['chat'], plan0 = existsSync(job.plan) ? readFileSync(job.plan) : null; let first = true;
    writeFileSync(job.plan, JSON.stringify(CHAT_PLAN));
    try {
      for (const th of job.themes || ['light', 'dark']) {
        await theme(th);
        if (first) { await open(s.url()); await sleep(s.wait); await ev('(document.getElementById("aiX")?.click(), 1)'); await chatScene(); first = false; }
        else await sleep(800);
        await capture('chat', th);
      }
      await ev('(document.getElementById("tcStop").click(), 1)');          // 停下假 AI，后面“提交 AI”那张才不排在它后面
      await until('document.getElementById("tcStop").hidden', 20000); await sleep(800);
      for (let k = 0; k < 5 && await ev('(b => (b && b.click(), !!b))(document.querySelector("#tcQueue [data-unq]"))'); k++) await sleep(600);   // 排队那条也删掉
      await ev('(document.getElementById("tcClose").click(), 1)'); await sleep(600);          // 收起对话栏（开着会记住，后面那张不要它）
    } finally { if (plan0) writeFileSync(job.plan, plan0); else rmSync(job.plan, { force: true }); }
  }
  if (names.includes('things')) {
    const s = SHOTS['things']; let first = true;
    for (const th of job.themes || ['light', 'dark']) {
      await theme(th);
      if (first) {
        await open(s.url()); await sleep(s.wait); for (const a of s.before) await act(a); await sleep(s.settle);
        const grp = 'document.querySelector(\'[data-tgrp="AI 在做"]\')';
        if (!await ev(`!!(${grp} && ${grp}.offsetParent)`)) await ev('(document.getElementById("stbtn").click(), 1)');        // 事项栏没开就点顶栏状态按钮
        if (!await until(`!!(${grp} && ${grp}.offsetParent)`)) throw new Error('事项栏没打开');
        await ev(`(${grp}.click(), 1)`); await sleep(800);
        if (!await until('!!document.querySelector("[data-awlog]")')) throw new Error('事项里没有“AI 在做”那一行');
        await ev('(document.querySelector("[data-awlog]").click(), 1)'); await sleep(1200);
        first = false;
      } else await sleep(800);
      await capture('things', th);
    }
  }
} catch (e) { console.error('截图停下：' + e.message); code = 2; }
finally { try { ch.kill(); } catch { } await sleep(300); rmSync(prof, { recursive: true, force: true }); }
process.exit(code);
