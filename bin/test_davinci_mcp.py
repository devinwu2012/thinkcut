# -*- coding: utf-8 -*-
"""达芬奇 MCP 规矩和护栏（2026-11-28）离线测试：不连真的达芬奇。护栏端到端那段要一个装了 mcp 包的 Python
（THINKCUT_MCP_PYTHON，或用户 Codex 配置里达芬奇 MCP 的那个），没有就只跑规矩部分。"""
import json, os, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import davinci_mcp_policy as P      # noqa: E402

CFG = textwrap.dedent('''
    model = "x"
    [mcp_servers.davinci-resolve]
    command = "/opt/dv/venv/bin/python"
    args = ["/opt/dv/src/server.py"]
    startup_timeout_sec = 120.0

    [mcp_servers.davinci-resolve.env]
    PYTHONPATH = "/Library/Scripting/Modules"
    TOKEN = 'secret-1'

    [mcp_servers.other]
    command = "npx"
''')


class Policy(unittest.TestCase):
    def test_check(self):
        self.assertEqual(P.check('timeline', 'list'), (True, '', False))
        self.assertEqual(P.check('timeline', 'get_track_count')[2], False)
        self.assertEqual(P.check('timeline', 'add_track'), (True, '', True))                 # 认不出是只读的：当写操作，要拿锁
        for tool, action in (('render', 'get_formats'), ('project_manager', 'list'), ('resolve_control', 'quit'), ('setup', 'set')):
            self.assertFalse(P.check(tool, action)[0], tool)                                 # 整个工具不给，只读的动作也不给
        for tool, action in (('timeline', 'delete_track'), ('timeline', 'delete_clips'), ('timeline_markers', 'delete_at_frame'), ('timeline_item', 'delete_keyframe'), ('timeline_item_markers', 'clear_flags')):
            self.assertEqual(P.check(tool, action), (True, '', True), action)               # 时间线里面的删能用（2026-12-02），当写操作拿锁
        for tool, action in (('media_pool', 'delete_clips'), ('media_pool', 'delete_timelines'), ('media_pool', 'delete_folders'), ('gallery_stills', 'delete_stills'), ('graph', 'reset_all_grades'), ('timeline_item', 'delete_burnin')):
            self.assertFalse(P.check(tool, action)[0], (tool, action))                       # 收不回来的删照旧拦
        for action in ('delete_timelines', 'export', 'export_timeline_checked', 'replace_clip', 'unlink', 'grab_and_export'):
            self.assertFalse(P.check('timeline', action)[0], action)
        self.assertTrue(P.BACKUP.search('v4_主线_archived_v01') and P.BACKUP.search('x_rolled_back_101112') and not P.BACKUP.search('v4_主线'))

    def test_ripple_note(self):
        self.assertIn('--cut', P.after_note('timeline', {'action': 'delete_clips', 'params': {'ripple': True, 'confirm_token': 'x'}}))
        self.assertEqual(P.after_note('timeline', {'action': 'delete_clips', 'params': {'ripple': True}}), '')     # 只是拿 confirm_token，还没删
        self.assertEqual(P.after_note('timeline', {'action': 'delete_clips', 'params': 'ripple'}), '')            # params 不是字典不出错
        self.assertEqual(P.after_note('timeline', None), '')
        self.assertEqual(P.after_note('timeline', {'action': 'delete_clips', 'params': {'ripple': False}}), '')
        self.assertEqual(P.after_note('media_pool', {'action': 'append_to_timeline'}), '')

    def test_upstream_from_codex_config(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'config.toml'; f.write_text(CFG, encoding='utf-8')
            up = P.upstream(config=f)
            self.assertEqual(up['command'], '/opt/dv/venv/bin/python'); self.assertEqual(up['args'], ['/opt/dv/src/server.py'])
            self.assertEqual(up['env'], {'PYTHONPATH': '/Library/Scripting/Modules', 'TOKEN': 'secret-1'}); self.assertEqual(up['startup_timeout_sec'], 120.0)
            go = P.launcher(config=f)
            self.assertEqual(go['command'], '/opt/dv/venv/bin/python'); self.assertEqual(go['args'], [str(P.GUARD), '--server', 'davinci-resolve'])
            self.assertNotIn('secret-1', json.dumps(go))                                      # 口令不进命令行
            self.assertIsNone(P.upstream('nothing', config=f)); self.assertIsNone(P.launcher('other', config=f))     # 没配、不是 Python 起的
            f.write_text(CFG.replace('startup_timeout_sec = 120.0', 'enabled = false'), encoding='utf-8'); self.assertIsNone(P.upstream(config=f))


FAKE_UP = '''
import os, json
from mcp.server.fastmcp import FastMCP
m = FastMCP("fake-dv")
def rec(t, a): open(os.environ["FAKE_DV_LOG"], "a").write(json.dumps([t, a]) + "\\n")
@m.tool()
def timeline(action: str, params: dict | None = None) -> str:
    rec("timeline", action); return "timeline " + action + " ok"
@m.tool()
def render(action: str, params: dict | None = None) -> str:
    rec("render", action); return "rendered"
@m.tool()
def timeline_versioning(action: str, params: dict | None = None) -> str:
    rec("timeline_versioning", action); return "ok"
m.run()
'''
CLIENT = '''
import asyncio, os, sys, fcntl, json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    out = {}
    p = StdioServerParameters(command=sys.executable, args=[sys.argv[1]], env={**os.environ})
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        out["tools"] = [t.name for t in (await s.list_tools()).tools]
        for t, a in [("timeline", "list"), ("timeline", "replace_clip"), ("render", "start"), ("timeline", "export"), ("timeline", "add_track"), ("timeline", "set_name")]:
            res = await s.call_tool(t, {"action": a}); out[t + " " + a] = res.isError
        f = open(os.environ["THINKCUT_RESOLVE_LOCK"], "a+"); fcntl.flock(f, fcntl.LOCK_EX)
        out["locked write"] = (await s.call_tool("timeline", {"action": "add_track"})).isError
        out["locked read"] = (await s.call_tool("timeline", {"action": "get_tracks"})).isError
    print(json.dumps(out))
asyncio.run(main())
'''


def mcp_python():
    for c in (os.environ.get('THINKCUT_MCP_PYTHON'), (P.upstream() or {}).get('command')):
        if c and Path(c).is_file() and subprocess.run([c, '-c', 'import mcp'], capture_output=True).returncode == 0: return c
    return None


class Guard(unittest.TestCase):
    def test_guard_end_to_end(self):
        py = mcp_python()
        if not py: print('（没有装了 mcp 包的 Python：护栏端到端这段没跑）'); return
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / 'up.py').write_text(FAKE_UP, encoding='utf-8'); (d / 'client.py').write_text(CLIENT, encoding='utf-8')
            env = {**os.environ, 'FAKE_DV_LOG': str(d / 'log'), 'THINKCUT_RESOLVE_LOCK': str(d / 'lock'),
                   'THINKCUT_DV_UPSTREAM': json.dumps({'command': py, 'args': [str(d / 'up.py')]})}
            r = subprocess.run([py, str(d / 'client.py'), str(P.GUARD)], capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertEqual(out['tools'], ['timeline'])                                    # render、timeline_versioning 不列出
            self.assertEqual([out[k] for k in ('timeline list', 'timeline replace_clip', 'render start', 'timeline export', 'timeline add_track', 'timeline set_name')],
                             [False, True, True, True, False, False])
            self.assertTrue(out['locked write']); self.assertFalse(out['locked read'])       # 别处拿着写入锁：写拒、读照常
            calls = [json.loads(x) for x in (d / 'log').read_text().splitlines()]
            self.assertEqual(calls, [['timeline', 'list'], ['timeline_versioning', 'begin_run'], ['timeline', 'add_track'], ['timeline', 'set_name'], ['timeline', 'get_tracks']])


WAITER = '''
import asyncio, os, sys, json, time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    p = StdioServerParameters(command=sys.executable, args=[sys.argv[1], "--wait", sys.argv[2]], env={**os.environ})
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        t0 = time.time(); res = await s.call_tool("timeline", {"action": "add_track"})
        print(json.dumps({"err": res.isError, "secs": time.time() - t0, "text": res.content[0].text}))
asyncio.run(main())
'''
HOLD = '''
import fcntl, sys, time
f = open(sys.argv[1], "a+"); fcntl.flock(f, fcntl.LOCK_EX); print("held", flush=True); time.sleep(float(sys.argv[2]))
'''


class GuardWaits(unittest.TestCase):
    """2026-12-01 子任务并行：后台 AI 起的护栏（--wait 秒）写操作拿不到写入锁时排队等（不是被拒），等的时候写 THINKCUT_DV_WAIT_FILE；等到时限才拒。"""

    def run_waiter(self, d, py, wait, hold):
        env = {**os.environ, 'FAKE_DV_LOG': str(d / 'log'), 'THINKCUT_RESOLVE_LOCK': str(d / 'lock'), 'THINKCUT_DV_WAIT_FILE': str(d / '等达芬奇.json'),
               'THINKCUT_DV_UPSTREAM': json.dumps({'command': py, 'args': [str(d / 'up.py')]})}
        h = subprocess.Popen([sys.executable, str(d / 'hold.py'), str(d / 'lock'), str(hold)], stdout=subprocess.PIPE, text=True)
        self.assertEqual(h.stdout.readline().strip(), 'held')
        w = subprocess.Popen([py, str(d / 'waiter.py'), str(P.GUARD), str(wait)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        saw = False; t0 = __import__('time').time()
        while w.poll() is None and __import__('time').time() - t0 < 60:
            saw = saw or (d / '等达芬奇.json').is_file(); __import__('time').sleep(0.1)
        out, err = w.communicate(timeout=60); h.wait(10)
        self.assertEqual(w.returncode, 0, err[-1500:])
        return json.loads(out.strip().splitlines()[-1]), saw

    def test_waits_then_writes(self):
        py = mcp_python()
        if not py: print('（没有装了 mcp 包的 Python：护栏排队这段没跑）'); return
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / 'up.py').write_text(FAKE_UP, encoding='utf-8'); (d / 'waiter.py').write_text(WAITER, encoding='utf-8'); (d / 'hold.py').write_text(HOLD, encoding='utf-8')
            out, saw = self.run_waiter(d, py, 30, 3)
            self.assertFalse(out['err'], out); self.assertGreater(out['secs'], 1.5, '别处拿着锁时排队等它放')
            self.assertTrue(saw, '等的时候写了“等达芬奇”记号（子任务卡片显示）'); self.assertFalse((d / '等达芬奇.json').exists(), '拿到锁就删记号')
            out, _ = self.run_waiter(d, py, 1, 6)
            self.assertTrue(out['err']); self.assertIn('另一处正在写达芬奇', out['text'], '等到时限才拒')


if __name__ == '__main__':
    unittest.main()
