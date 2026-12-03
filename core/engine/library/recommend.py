"""往期素材推荐：配 B-roll、写分镜之前，程序自己按这一期的口播逐句查素材库，结果写进 02_制作/往期素材推荐.json。

2026-12-03 用户：“那个放变压器的盒子，之前视频就有，但这个视频他不知道……每次用 B-roll 素材的时候，他可以直接在我们的素材库里找，或者根据素材库给我一些推荐。”
以前“先查素材库”只写在说明里，AI 常常没查（有一期审片时用户点名后才去找）。现在 broll.py plan 和 library.py suggest 都自动出推荐，
审片台“素材库”面板也读这个文件。只读素材，不复制、不挪。
"""
import time
from pathlib import Path

from ..broll.index import atomic_json
from . import catalog, search


def recommend(folder, *, index_dir=catalog.INDEX_DIR, root=catalog.VIDEOS_ROOT, per=3, write=True, refresh=True, log=print):
    folder = Path(folder).expanduser().resolve()
    fresh = catalog.refresh(root=root, index_dir=index_dir, exclude=[folder], log=log) if refresh else {'updated': [], 'notes': [], 'skipped': None}
    lines, source = catalog.project_lines(folder)
    rows = []
    if lines and (Path(index_dir)/'素材库.sqlite').exists():
        for hit in search.suggest(index_dir, lines, exclude_projects=(folder.name,), per=per):
            first = hit.pop('first')
            group = [lines[n-1] for n in hit['行']]
            rows.append({'口播': hit['口播'], '镜头': sorted({g['shot'] for g in group if g.get('shot')}),
                         '时间': [round(group[0]['start'], 2), round(group[-1]['end'], 2)] if first.get('start') is not None else None,
                         '候选': [search.brief(c) for c in hit['候选']]})
    value = {'version': 1, 'project': folder.name, 'made_at': time.strftime('%Y-%m-%d %H:%M:%S'), '口播来源': source or '（这一期还没有口播转写或分镜）',
             '说明': '程序按这一期口播逐句查素材库（跨期的实拍、照片、动画镜头），排除本期自己的素材。合适的直接用（实拍用 broll.py plan --file <路径>，动画沿用“动画工程”），'
                     '用了往期素材交给用户时说一句是哪期的；不合适就不用，不硬凑。',
             '素材库更新': fresh, '推荐': rows}
    if write and (folder/'02_制作').is_dir():
        atomic_json(folder/catalog.SUGGEST_FILE, value)
        value['file'] = str(folder/catalog.SUGGEST_FILE)
    return value


def format_recommend(value, limit=12):
    rows = value['推荐']
    head = [f"往期素材推荐（{value['口播来源']}）：{len(rows)} 句对上了素材库里别期的素材" + (f"，全文在 {value['file']}" if value.get('file') else '')]
    fresh = value.get('素材库更新') or {}
    if fresh.get('updated'):
        head.append('素材库先补了：'+'、'.join(fresh['updated']))
    if fresh.get('skipped'):
        head.append('素材库这次没更新：'+fresh['skipped'])
    if not rows:
        head.append('素材库里没有合适的：这一期的口播没对上往期素材。')
    for row in rows[:limit]:
        where = ('、'.join(row['镜头']) + ' ') if row['镜头'] else (f"{row['时间'][0]:.1f}s " if row.get('时间') else '')
        head.append(f"· {where}「{row['口播'][:40]}」")
        for c in row['候选']:
            head.append(f"    - [{c['类别']}] {c['项目']}：{c['描述'][:50]}  {c['路径']}" + (f"（{c['片段']}）" if c.get('片段') else ''))
    if len(rows) > limit:
        head.append(f'……还有 {len(rows)-limit} 句，见文件')
    return '\n'.join(head)
