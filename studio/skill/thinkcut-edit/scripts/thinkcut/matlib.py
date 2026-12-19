"""往期素材推荐：words 之后在后台按这一期口播逐句查跨期素材库，写 02_制作/往期素材推荐.json（2026-12-03 用户定）。

用户原话：“每次用 B-roll 素材的时候，他可以直接在我们的素材库里找，或者他根据素材库给我一些推荐。”
素材库本身在 core/engine/library（索引在 程序目录/素材库/索引）；原素材只读。搜素材、看推荐用 core/bin/library.py。
"""
import subprocess
import sys
from pathlib import Path

from .common import THINKCUT_DIR

_core = str(THINKCUT_DIR / 'core')
if _core not in sys.path:
    sys.path.append(_core)


class Oops(Exception):
    """素材库读不到时给人看的一句话。"""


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
