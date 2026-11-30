// 界面端到端检查的浏览器那一半（2026-11-29 QA走查）：无头 Chrome（DevTools 协议，不装别的包）照清单在真页面上点、按键、打字、等结果。
// 由 bin/test_e2e_ui.py（离线：替身达芬奇、替身 AI）和 bin/check_real.py（本机真达芬奇）调用：node bin/e2e_ui.mjs '<JSON>'
//   JSON：{ steps: [...], width, height, shots: 截图放哪个文件夹（可不写） }
//   每步 { name, do, ... }：
//     open  url                      打开网址（等页面载入）
//     click sel [text] [nth]         真鼠标点：找看得见、没禁用、文字以 text 开头的那个；点之前查它没被别的东西盖住（盖住算没过）
//     key   key code [mods]          按一个键（空格：key " " code "Space"）
//     type  text                     往当前焦点处打字
//     js    code                     在页面里跑一段（可以 await），返回真才算过（返回值记在结果里）
//     wait  expr [ms]                等页面里这个表达式变真（默认 10 秒），到时间还不真算没过
//     sleep ms
//     shot  file                     截图（shots 文件夹里）
// 输出：每步一行 JSON {name, ok, value?, error?}，最后一行 {done: true, failed: N}。有没过的退出码 1；Chrome 找不到或起不来退出码 3。
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const { findChrome, chromeCandidates, NO_CHROME } = await import(resolve(HERE, '../studio/skill/thinkcut-edit/scripts/tools/chrome.mjs'));
const job = JSON.parse(process.argv[2] || '{}');
const W = job.width || 1440, H = job.height || 900;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const CHROME = findChrome();
if (!CHROME) { console.error(NO_CHROME + chromeCandidates().join('、')); process.exit(3); }
const port = 9300 + Math.floor(Math.random() * 400);
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), 'thinkcut-e2e-'));
const ch = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, `--window-size=${W},${H}`, '--hide-scrollbars',
  '--no-first-run', '--no-default-browser-check', '--lang=zh-CN', 'about:blank'], { stdio: 'ignore' });
let ws, id = 0; const pend = new Map(); const waiters = [];
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pend.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: `(async () => (${expr}))()`, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception?.description || JSON.stringify(r.exceptionDetails)).slice(0, 400));
  return r.result.value;
};
const until = async (expr, ms = 10000) => { const end = Date.now() + ms; let last; while (Date.now() < end) { try { last = await ev(expr); if (last) return last; } catch (e) { last = String(e.message || e); } await sleep(150); } throw new Error(`等了 ${ms / 1000} 秒还没等到：${expr.slice(0, 160)}（最后是 ${JSON.stringify(last)}）`); };

// 找要点的那个元素：看得见、没禁用、文字以 text 开头；返回它中心点和“这一点上最上面的是不是它”
const FIND = (sel, text, nth) => `(() => { const t = ${JSON.stringify(text || '')};
  const all = [...document.querySelectorAll(${JSON.stringify(sel)})].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.disabled && getComputedStyle(e).visibility !== 'hidden' && (!t || e.textContent.trim().startsWith(t)); });
  const el = all[${nth || 0}]; if (!el) return { found: 0 };
  el.scrollIntoView({ block: 'center', inline: 'nearest' }); const r = el.getBoundingClientRect(); const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const top = document.elementFromPoint(x, y); const hit = !!top && (top === el || el.contains(top) || top.contains(el) && top.closest('label,button,summary') === top);
  return { found: all.length, x, y, hit, top: top ? (top.id ? '#' + top.id : top.tagName.toLowerCase() + '.' + String(top.className).split(' ')[0]) + '「' + top.textContent.trim().slice(0, 16) + '」' : '' }; })()`;

async function step(s) {
  if (s.do === 'open') {
    const loaded = new Promise(r => waiters.push(r)); await send('Page.navigate', { url: s.url }); await Promise.race([loaded, sleep(15000)]); return true;
  }
  if (s.do === 'click') {
    const end = Date.now() + (s.ms || 6000); let f;
    while (Date.now() < end) { f = await ev(FIND(s.sel, s.text, s.nth)); if (f.found) break; await sleep(150); }
    if (!f.found) throw new Error(`页面上找不到能点的 ${s.sel}${s.text ? '“' + s.text + '”' : ''}`);
    await sleep(120); f = await ev(FIND(s.sel, s.text, s.nth));
    if (!f.hit) throw new Error(`${s.sel}${s.text ? '“' + s.text + '”' : ''} 被别的东西盖住了，点不到：上面是 ${f.top}`);
    const p = { x: f.x + (s.dx || 0), y: f.y, button: 'left', clickCount: 1 };
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: p.x, y: p.y });
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', ...p }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', ...p });
    await sleep(s.after ?? 350); return true;
  }
  if (s.do === 'key') {
    const m = s.mods || 0, base = { key: s.key, code: s.code, modifiers: m, windowsVirtualKeyCode: s.vk || (s.key === ' ' ? 32 : s.key === 'Escape' ? 27 : s.key === 'Enter' ? 13 : s.key.toUpperCase().charCodeAt(0)) };
    await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base }); await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base }); await sleep(s.after ?? 350); return true;
  }
  if (s.do === 'type') { await send('Input.insertText', { text: s.text }); await sleep(s.after ?? 300); return true; }
  if (s.do === 'js') { const v = await ev(s.code); if (!v) throw new Error(`返回了 ${JSON.stringify(v)}`); return v; }
  if (s.do === 'wait') return await until(s.expr, s.ms);
  if (s.do === 'sleep') { await sleep(s.ms); return true; }
  if (s.do === 'shot') {
    if (!job.shots) return true; mkdirSync(job.shots, { recursive: true });
    const r = await send('Page.captureScreenshot', { format: 'jpeg', quality: 80 }); writeFileSync(join(job.shots, s.file), Buffer.from(r.data, 'base64')); return s.file;
  }
  throw new Error('不认识的步骤：' + s.do);
}

let failed = 0, code = 0;
try {
  let tgt;
  for (let k = 0; k < 80; k++) { try { tgt = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(x => x.type === 'page'); if (tgt) break; } catch { } await sleep(150); }
  if (!tgt) { console.error('Chrome 没起来'); code = 3; throw new Error('no chrome'); }
  ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.id && pend.has(d.id)) { const p = pend.get(d.id); pend.delete(d.id); d.error ? p.rej(new Error(d.error.message)) : p.res(d.result); }
    else if (d.method === 'Page.loadEventFired') waiters.splice(0).forEach(r => r()); };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: false });
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  for (const s of job.steps || []) {
    let out;
    try { out = { name: s.name || s.do, ok: true, value: await step(s) }; }
    catch (e) { out = { name: s.name || s.do, ok: false, error: String(e.message || e) }; failed++;
      if (job.shots) { try { await step({ do: 'shot', file: `没过_${(s.name || s.do).replace(/[\/\s]/g, '_').slice(0, 40)}.jpg` }); } catch { } } }
    console.log(JSON.stringify(out));
    if (!out.ok && s.must !== false && job.stopOnFail) break;
  }
} catch (e) { if (!code) { console.error(String(e.message || e)); code = 3; } }
finally { try { ws && ws.close(); } catch { } ch.kill('SIGKILL'); await sleep(200); try { rmSync(prof, { recursive: true, force: true }); } catch { } }
console.log(JSON.stringify({ done: true, failed }));
process.exit(code || (failed ? 1 : 0));
