"""Work-directory inference, shared ledger registry, and local SDK write lock."""
from contextlib import contextmanager
from pathlib import Path
import fcntl
import json
import os
import sys
from .ledger import save_ledger
from ._util import digest


def thinkcut_root(path):
    """标准项目根（有 项目.json 和 01_原始素材）；不是就返回 None。"""
    for a in [Path(path), *Path(path).parents]:
        if (a/'项目.json').is_file() and (a/'01_原始素材').is_dir():
            return a
    return None


def project_work_dir(project_dir):
    """Prefer existing work; 标准项目新建在 02_制作/B-roll_AI（2026-10-24）；never move it."""
    root = Path(project_dir).expanduser().absolute()
    old = root/'B-roll_AI'
    if old.exists():
        return old
    thinkcut = thinkcut_root(root)
    return thinkcut/'02_制作'/'B-roll_AI' if thinkcut else old


def work_project_dir(work):
    work = Path(work)
    if work.name == 'B-roll_AI' and work.parent.name == '02_制作' and thinkcut_root(work.parent.parent) == work.parent.parent:
        return work.parent.parent
    return work.parent


def infer_work_dir(model, project_dir=None):
    if project_dir:
        return project_work_dir(project_dir)
    paths = {Path(m['media_path']) for m in model['items'] if m['type']=='video' and m['track']==1 and m.get('media_path')}
    if not paths or any(not p.is_absolute() for p in paths):
        raise ValueError('无法从V1推出项目目录；下一步：请确认一次 --project-dir')
    # Recognized production folders; otherwise all V1 sources must share a parent.
    markers = ('视频素材','原片','a-roll','aroll','口播','拍摄')
    roots = set()
    for p in paths:
        # Prefer production folders to nested categories such as 3.2音乐素材.
        marker = next((a for a in p.parents if any(x in a.name.casefold() for x in markers)),None)
        if marker is None:marker=next((a for a in p.parents if '素材' in a.name),None)
        parent=marker.parent if marker is not None else p.parent
        roots.add(parent)
    if len(roots)!=1:
        raise ValueError('V1源片分属不同目录，无法唯一推出项目；下一步：请确认一次 --project-dir')
    return project_work_dir(roots.pop())


def _dv_wait(handle):
    """设了 THINKCUT_DV_WAIT（最多等几秒）时拿不到达芬奇写入锁就排队等，设了 THINKCUT_DV_WAIT_FILE 就在等的时候写这个文件（2026-12-01；和 thinkcut resolve.dv_wait 同一个做法）。
    没设（平常在对话里跑）、或等到时限：照旧抛出 BlockingIOError。"""
    import fcntl,time,json as _j
    try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);return
    except BlockingIOError:
        try:limit=float(os.environ.get('THINKCUT_DV_WAIT') or 0)
        except ValueError:limit=0
        if limit<=0:raise
    t0=time.time();mark=os.environ.get('THINKCUT_DV_WAIT_FILE')
    print(f'达芬奇正被别的命令写着，排队等它做完（最多等 {int(limit//60)} 分钟）…',file=sys.stderr,flush=True)
    if mark:
        try:Path(mark).write_text(_j.dumps({'等':'达芬奇','进程':os.getpid(),'开始':time.strftime('%F %T')},ensure_ascii=False),encoding='utf-8')
        except OSError:pass
    try:
        while True:
            time.sleep(0.5)
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);return
            except BlockingIOError:
                if time.time()-t0>limit:raise
    finally:
        if mark:
            try:Path(mark).unlink()
            except OSError:pass


@contextmanager
def write_lock(path=None):
    # 没指定路径时：环境变量 THINKCUT_RESOLVE_LOCK（测试换成临时文件；bin/edit_project.py 的 resolve_write_lock 认同一个名字），再到本机默认锁
    path = Path(path or os.environ.get('THINKCUT_RESOLVE_LOCK') or Path.home()/'.cache/ai-talking-head-edit/resolve-write.lock')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+') as handle:
        try:
            _dv_wait(handle)
        except BlockingIOError as exc:
            raise RuntimeError('另一处正在写达芬奇，请等待后重试') from exc
        try:
            handle.seek(0);handle.truncate();handle.write(str(os.getpid()));handle.flush()
            yield
        finally:
            fcntl.flock(handle,fcntl.LOCK_UN)
    # Keep the inode: deleting a flock file would allow two separate locks.


def register(index_path, ledger, work_dir):
    if not index_path:
        raise ValueError('请配置 NAS 台账索引路径 ledger_index')
    path = Path(index_path)
    with write_lock(path.with_suffix('.lock')):
        data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'version':3,'entries':{}}
        work = Path(work_dir).absolute()
        parts = work.parts
        volume = parts[2] if len(parts)>2 and parts[1]=='Volumes' else ''
        relative = str(Path(*parts[3:])) if volume else str(work)
        key = digest({k:ledger.get(k) for k in ('project','database','timeline','lineage')})
        data['entries'][key] = {k:ledger.get(k) for k in ('project','database','timeline','lineage')} | {'volume':volume,'work_dir':relative,'learned':ledger.get('last_learned')}
        save_ledger(path,data)
    return key
