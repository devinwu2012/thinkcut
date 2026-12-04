"""审片台“素材库”面板的后台：搜跨期素材库、读这一期的往期素材推荐、出缩略图（2026-12-03 用户定）。

用户原话：“每次用 B-roll 素材的时候，他可以直接在我们的素材库里找，或者他根据素材库给我一些推荐。”
面板只读：搜索、看图、看视频；点“用这条”只是把这条素材写进对话输入框，用户自己点发送才交给 AI。
素材库本身在 core/engine/library（索引在 程序目录/素材库/索引）；原素材只读，缩略图存在索引的 缓存/thumbs 里。
"""
import json
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import board
from .common import THINKCUT_DIR

_core = str(THINKCUT_DIR / 'core')
if _core not in sys.path:
    sys.path.append(_core)

CATS = {'实拍': {'B roll', '分镜引用视频', '分镜引用图片', '未整理'}, '动画': {'动画'}, '封面': {'封面'}}
_lock = threading.Lock()
_state = {'refreshing': False, 'last': 0.0, 'note': '', 'suggesting': False}
REFRESH_EVERY = 600      # 面板打开时最多十分钟补一次库


class Oops(board.Oops):
    """面板上直接给人看的一句话。"""


def _lib():
    try:
        from engine.library import catalog, recommend, search
    except ImportError as error:      # 程序文件夹不完整（公开版裁掉了、盘没挂上）
        raise Oops(f'素材库程序读不到（{error}）') from None
    return catalog, recommend, search


def _index():
    catalog, _, _ = _lib()
    return Path(catalog.INDEX_DIR)


def _project(job):
    """这一期的项目文件夹（往上找有 01_原始素材 的那层）；不是标准项目返回 None。"""
    folder = Path(job.dir).resolve()
    return next((p for p in [folder, *folder.parents] if (p / '01_原始素材').is_dir()), None)


def _root(job):
    """(放片子的文件夹, 这一期项目文件夹)。放片子的文件夹按这一期所属 IP 的配置；
    这一期不在它下面（或它的 finish 里）——临时、测试、试验项目——返回 (None, 项目)：不补库、不出推荐，免得写进真实素材库（2026-12-03 代码审查）。"""
    catalog, _, _ = _lib()
    here = _project(job)
    try:
        configured = Path(catalog.thinkcut_config.load(project=here).path('片子文件夹')) if here else None
    except (SystemExit, Exception):      # noqa: BLE001  配置读不了：退回默认 IP 的片子文件夹
        configured = None
    roots = {Path(r).resolve() for r in (configured, catalog.VIDEOS_ROOT) if r}
    if here is None:
        return None, None
    try:
        finished = catalog.thinkcut_config.load(project=here).get('做完的片子子文件夹') or catalog.FINISHED_NAME
    except (SystemExit, Exception):      # noqa: BLE001
        finished = catalog.FINISHED_NAME
    for root in roots:
        if here.parent == root or (here.parent.name in (finished, catalog.FINISHED_NAME) and here.parent.parent == root):
            return root, here
    return None, here


def refresh_bg(job, force=False):
    """后台补库：不挡搜索，补完下次搜就是新的。"""
    with _lock:
        if _state['refreshing'] or (not force and time.time() - _state['last'] < REFRESH_EVERY):
            return False
        _state['refreshing'] = True

    def run():
        try:
            catalog, _, _ = _lib()
            root, _ = _root(job)
            if root is None:
                _state['note'] = '这个项目不在放片子的文件夹里（临时或试验项目），素材库只搜不补'
                return
            fresh = catalog.refresh(root=root, index_dir=_index(), log=lambda *_: None, build_missing=True)
            _state['note'] = ('刚把这些项目补进了素材库：' + '、'.join(fresh['updated'])) if fresh['updated'] else (fresh['skipped'] or '')
        except Exception as error:      # noqa: BLE001  补不了就用现有的库，面板上说一句
            _state['note'] = f'素材库这次没补上：{error}'
        finally:
            _state['refreshing'] = False
            _state['last'] = time.time()
    threading.Thread(target=run, daemon=True, name='素材库补库').start()
    return True


def find(job, q, cat=''):
    q = str(q or '').strip()
    if not q:
        raise Oops('写几个字再搜：比如“变压器箱”，或者粘一句口播')
    if len(q) > 200:
        q = q[:200]
    _, _, search = _lib()
    index = _index()
    if not (index / '素材库.sqlite').exists():
        refresh_bg(job, force=True)
        raise Oops('素材库还在建，过一两分钟再搜')
    refresh_bg(job)
    cats = CATS.get(cat)
    rows = search.find(index, q, limit=30, categories=cats)      # “全部”不带封面（封面单独一栏，2026-12-03 代码审查）
    _, here = _root(job)
    items = [card(r, here) for r in rows]
    empty = '' if items else search.format_results(rows)
    return {'ok': True, 'q': q, 'cat': cat, 'items': items, 'empty': empty, 'note': _state['note'], 'refreshing': _state['refreshing']}


def card(item, here=None):
    """页面上一张卡片要的字段。id 是素材库里的条目号，缩略图、看原片都按它找文件，页面传不了任意路径。"""
    used = item.get('用在哪') or [{'项目': u.split(' ')[0], '镜头': '', '口播': u} for u in item.get('用过', [])]
    return {'id': _id_of(item['路径'], item.get('片段')), 'cat': item['类别'], 'project': item['项目'], 'path': item['路径'],
            'mine': bool(here) and item['项目'] == here.name,
            'desc': item.get('描述') or '', 'why': item.get('匹配理由') or item.get('理由') or '', 'note': item.get('注意') or '',
            'use': item.get('用途说明') or '', 'clip': item.get('片段') or '', 'tool': (item.get('动画工程') or [''])[0],
            'orient': item.get('横竖') or '', 'secs': item.get('时长秒') or 0,
            'used': [f"{u.get('项目', '')} {u.get('镜头', '')}「{str(u.get('口播', ''))[:40]}」".strip() for u in used[:2]]}


def _id_of(path, clip=''):
    import hashlib
    return hashlib.sha1(f'{path}|{clip or ""}'.encode()).hexdigest()[:16]


def suggestions(job):
    """这一期的往期素材推荐（02_制作/往期素材推荐.json，AI 配 B-roll 前、或面板里点“重新找”时写的）。"""
    catalog, _, _ = _lib()
    _, here = _root(job)
    path = (here / catalog.SUGGEST_FILE) if here else None
    base = {'ok': True, 'running': _state['suggesting'], 'note': _state['note']}
    if not path or not path.is_file():
        return {**base, 'rows': [], 'made': '', 'source': '', 'none': '这一期还没找过往期素材' if here else '这个项目没有 01_原始素材，不是标准项目'}
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        rows = [{'text': str(r['口播']), 'shots': list(r.get('镜头') or []), 't': r.get('时间'),
                 'items': [card(c, here) for c in r.get('候选', [])]} for r in value.get('推荐', [])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):      # 文件坏了、被手改坏了：说一句，不报错
        return {**base, 'rows': [], 'made': '', 'source': '', 'none': '往期素材推荐.json 读不了，点“重新找”再生成一份'}
    return {**base, 'rows': rows, 'made': value.get('made_at', ''), 'source': value.get('口播来源', ''),
            'none': '' if rows else '这一期的口播没对上往期素材'}


def suggest_run(job):
    with _lock:
        if _state['suggesting']:
            return {'ok': True, 'running': True}
        _state['suggesting'] = True
    root, here = _root(job)
    if not here or root is None:
        _state['suggesting'] = False
        raise Oops('这个项目没有 01_原始素材，找不了往期素材' if not here else '这个项目不在放片子的文件夹里（临时或试验项目），不出往期素材推荐')

    def run():
        try:
            _, recommend, _ = _lib()
            recommend.recommend(here, index_dir=_index(), root=root, log=lambda *_: None)
            _state['last'] = time.time()
        except Exception as error:      # noqa: BLE001
            _state['note'] = f'找往期素材没成：{error}'
        finally:
            _state['suggesting'] = False
    threading.Thread(target=run, daemon=True, name='往期素材推荐').start()
    return {'ok': True, 'running': True}


def _lookup(ident):
    """按卡片 id 找回素材库里的那条（只认素材库里登记过的文件）。"""
    if not ident or len(ident) != 16 or not all(c in '0123456789abcdef' for c in ident):
        return None
    index = _index()
    path = index / '素材库.sqlite'
    if not path.exists():
        return None
    db = sqlite3.connect(f'file:{path}?mode=ro&immutable=1', uri=True)
    try:
        for (raw,) in db.execute('SELECT 记录 FROM 素材'):
            record = json.loads(raw)
            if not record.get('path'):
                continue
            clip = record.get('clip') or {}
            span = f"{clip.get('start', 0):.2f}–{clip.get('end', 0):.2f} 秒" if record['kind'] == '动画' and clip else ''
            if _id_of(record['path'], span) == ident:
                return record
    finally:
        db.close()
    return None


def media_file(ident):
    record = _lookup(ident)
    if not record or not Path(record['path']).is_file() or (record.get('clip') or {}).get('stale'):      # 成片比分镜旧：那一段对不上，不给看
        return None, None
    return Path(record['path']), record


def thumb(ident):
    """一张 360 宽的缩略图（照片缩小；视频、动画取这一段三分之一处的一帧），存在索引的 缓存/thumbs。"""
    path, record = media_file(ident)
    if not path:
        return None
    out = _index() / '缓存' / 'thumbs' / f'{ident}.jpg'
    if out.is_file() and out.stat().st_mtime >= path.stat().st_mtime:
        return out.read_bytes()
    out.parent.mkdir(parents=True, exist_ok=True)
    clip = record.get('clip') or {}
    photo = record.get('media_kind') == 'photo' or path.suffix.lower() in ('.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp')
    seek = [] if photo else ['-ss', f"{float(clip.get('start') or 0) + max(0.0, float((clip.get('end') or 0) - (clip.get('start') or 0) or record.get('duration_seconds') or 0)) / 3:.2f}"]
    temp, full = out.with_suffix('.tmp.jpg'), out.with_suffix('.full.jpg')
    source = path
    try:
        if path.suffix.lower() in ('.heic', '.heif'):      # iPhone 照片是好几块拼的：先解成整张图再缩（直接加 scale 会报错）
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-frames:v', '1', str(full)], check=True, capture_output=True, timeout=30)
            source = full
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *seek, '-i', str(source), '-frames:v', '1', '-vf', 'scale=360:-2', '-q:v', '4', str(temp)],
                       check=True, capture_output=True, timeout=30)
        temp.replace(out)
    except (OSError, subprocess.SubprocessError):
        temp.unlink(missing_ok=True)
        if not photo or not _sips(path, out):      # 超大照片（24000×12000 的量房全景图）ffmpeg 解不了：换 macOS 自带的 sips 缩
            return None
    finally:
        full.unlink(missing_ok=True)
    return out.read_bytes()


def after_words(job, say=print, spawn=subprocess.Popen):
    """words 生成字时间以后：在后台按这一期口播逐句查往期素材，写 02_制作/往期素材推荐.json（不挡 words，长口播也不用等，2026-12-03 代码审查）。
    写分镜规格之前 AI 就看得到哪几句以前拍过、画过。不是标准项目、不在放片子的文件夹里（临时、试验项目）、素材库没建都不跑。"""
    try:
        root, here = _root(job)
        catalog, _, _ = _lib()
        if here is None or root is None or not (_index() / '素材库.sqlite').exists():
            return None
        cli = THINKCUT_DIR / 'core' / 'bin' / 'library.py'
        spawn([sys.executable, str(cli), '--index', str(_index()), '--root', str(root), 'suggest', str(here)],
              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as error:      # noqa: BLE001
        say(f'往期素材推荐这次没起来（{error}），不影响后面；写分镜前可以手动跑 library.py suggest')
        return None
    target = here / catalog.SUGGEST_FILE
    say(f'往期素材推荐在后台生成（一般几秒到一分钟）：{target}；写分镜规格前先看它（还没出来就跑 python3 {cli} suggest "{here}"）')
    return target


def _sips(path, out):
    temp = out.with_suffix('.tmp.jpg')
    try:
        subprocess.run(['sips', '-Z', '360', '-s', 'format', 'jpeg', str(path), '--out', str(temp)], check=True, capture_output=True, timeout=60)
        temp.replace(out)
        return True
    except (OSError, subprocess.SubprocessError):
        temp.unlink(missing_ok=True)
        return False
