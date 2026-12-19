# -*- coding: utf-8 -*-
"""达芬奇 MCP 护栏（2026-11-28）：MCP 客户端（Claude、Codex 的配置里把达芬奇 MCP 换成它）启动的是它，它再启动用户装的达芬奇 MCP，把调用一条条转过去。
规矩在 bin/davinci_mcp_policy.py：不列出、也不转整个禁用的工具；按动作名拒删除、渲染导出这类动作；写操作先拿达芬奇写入锁（和 ThinkCut 程序同一把），
拿不到就拒（带 --wait 秒或设了 THINKCUT_DV_WAIT 时排队等，2026-12-01）；第一次写之前开一个批次，同一次 AI 处理只多一条 _archived 备份时间线。
用达芬奇 MCP 自己的 Python 跑（要它装的 mcp 包）：<那个 python> davinci_mcp_guard.py [--server davinci-resolve]
测试：THINKCUT_DV_UPSTREAM 给一段 JSON（command、args、env）就不读 Codex 配置。
"""
import asyncio
import contextlib
import fcntl
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import davinci_mcp_policy as P          # noqa: E402

from mcp import ClientSession, StdioServerParameters, types      # noqa: E402
from mcp.client.stdio import stdio_client                        # noqa: E402
from mcp.server.lowlevel import Server                           # noqa: E402
from mcp.server.stdio import stdio_server                        # noqa: E402


def refuse(text):
    return types.CallToolResult(content=[types.TextContent(type='text', text='ThinkCut 护栏拦下：' + text)], isError=True)


WAIT = {'s': None}           # 命令行 --wait 秒（启动护栏时可加）


def wait_limit():
    """带了 --wait 秒、或设了环境变量 THINKCUT_DV_WAIT 时（2026-12-01）：拿不到写入锁就排队等；都没有就不等、直接拒（老做法）。"""
    try: return max(0.0, float(WAIT['s'] if WAIT['s'] is not None else os.environ.get('THINKCUT_DV_WAIT') or 0))
    except ValueError: return 0.0


async def acquire(f, limit, tick=0.5):
    """拿写入锁：先试一次；拿不到且 limit>0 就每 tick 秒再试，设了 THINKCUT_DV_WAIT_FILE 就在等的时候写这个文件（谁在等）。拿到 True，等到时限 False。"""
    def once():
        try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return True
        except BlockingIOError: return False
    if once(): return True
    if limit <= 0: return False
    mark = os.environ.get('THINKCUT_DV_WAIT_FILE'); t0 = time.time()
    if mark:
        with contextlib.suppress(OSError): Path(mark).write_text(json.dumps({'等': '达芬奇', '什么': '达芬奇 MCP 写操作', '进程': os.getpid(), '开始': time.strftime('%F %T')}, ensure_ascii=False), encoding='utf-8')
    try:
        while time.time() - t0 < limit:
            await asyncio.sleep(tick)
            if once(): return True
        return False
    finally:
        if mark:
            with contextlib.suppress(OSError): Path(mark).unlink()


@contextlib.asynccontextmanager
async def write_lock(limit=None):
    """拿达芬奇写入锁：别的会话、ThinkCut 程序正在写达芬奇时，设了等待时限就排队等（最多 wait_limit() 秒），没设不等；没拿到就返回 None。"""
    path = P.lock_file(); path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, 'a+', encoding='utf-8')
    try:
        if not await acquire(f, wait_limit() if limit is None else limit):
            yield None; return
        try:
            f.seek(0); f.truncate(); f.write(json.dumps({'谁': 'AI 经达芬奇 MCP', '进程': os.getpid(), '开始': time.strftime('%Y-%m-%d %H:%M:%S')}, ensure_ascii=False)); f.flush()
            yield f
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
    finally:
        f.close()


async def run(name):
    up = json.loads(os.environ['THINKCUT_DV_UPSTREAM']) if os.environ.get('THINKCUT_DV_UPSTREAM') else P.upstream(name)
    if not up: sys.exit(f'没找到 {name} 的启动方式（Codex 配置 [mcp_servers.{name}]）')
    params = StdioServerParameters(command=up['command'], args=list(up.get('args') or []), env={**os.environ, **(up.get('env') or {})}, cwd=up.get('cwd') or None)
    state = {'run': False}
    async with stdio_client(params) as (r, w), ClientSession(r, w) as up_s:
        info = await up_s.initialize()
        server = Server(name, instructions=(getattr(info, 'instructions', None) or '') +
                        '\n\nThinkCut 护栏：渲染导出、删除、切换工程、装插件这些工具和动作已禁用；写操作要拿达芬奇写入锁，别的会话在写时会被拒，等一会儿再试。'
                        '设速度、交付口播、配 B-roll、花字、建审核线、导出走 ThinkCut 自己的命令行程序。')

        @server.list_tools()
        async def list_tools():
            return [t for t in (await up_s.list_tools()).tools if t.name not in P.TOOLS_OFF]

        @server.call_tool(validate_input=False)
        async def call_tool(tool, arguments):
            arguments = arguments or {}
            ok, why, write = P.check(tool, arguments.get('action'))
            if not ok: return refuse(f'{tool} {arguments.get("action") or ""}：{why}')
            if not write: return await up_s.call_tool(tool, arguments)
            async with write_lock() as held:
                if held is None: return refuse('另一处正在写达芬奇（ThinkCut 程序或别的会话），等它做完再试' + (f'（已经排队等了 {int(wait_limit() // 60)} 分钟）' if wait_limit() else ''))
                if not state['run']:                   # 同一次处理的修改并成一批：只多一条备份时间线
                    with contextlib.suppress(Exception):
                        await up_s.call_tool('timeline_versioning', {'action': 'begin_run', 'params': {'label': 'ThinkCut AI', 'initiator': 'thinkcut'}})
                    state['run'] = True
                res = await up_s.call_tool(tool, arguments)
                note = ''
                with contextlib.suppress(Exception): note = P.after_note(tool, arguments)
                if note and not getattr(res, 'isError', False):
                    with contextlib.suppress(Exception): res.content.append(types.TextContent(type='text', text=note))
                return res

        @server.list_prompts()
        async def list_prompts(): return []

        async with stdio_server() as (sr, sw):
            await server.run(sr, sw, server.create_initialization_options())


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    name = a[a.index('--server') + 1] if '--server' in a else P.NAME
    if '--wait' in a: WAIT['s'] = a[a.index('--wait') + 1]
    asyncio.run(run(name))


if __name__ == '__main__':
    main()
