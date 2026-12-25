"""AI artwork uses the same image references as attachments and sourced images."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys

from PIL import Image
from ai_contract import Problem
from xiumi_writer.document import prepare_image

REFS = tuple(f'G{i}' for i in range(1, 13))
LIMIT = 16 * 1024 * 1024
EXAMPLE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'config/lifeng-card.png'

BRIEF = """
优先使用本期材料中适合直接刊发的原图，再考虑有明确来源、可以使用的已有图片。仅当版式确实需要且缺合适图片，或用户明确要求时，才调用内置图像生成工具制作专业配图。无需配图的段落保持纯文字。禁止生成或改画二维码、证件、单位标志，禁止把生成图冒充真实人物照片或活动现场。原始事实、主体和时间地点只认本期材料。
成图必须是单独的高清 PNG，构图有层次，适合手机阅读。逐字核对汉字、数字、标点和原稿，检查留白、边缘和对比度，有错自行重画。仅存放到本次任务目录，按 G1.png 到 G12.png 命名。与 P、W 图相同，在条目 image 中只填编号如 G1，不要填写路径、网址、Base64 或把生成图放入 webImages。不得用联系表、参考图、网页截图或空白图冒充成图。先保存并检查成图，再提交完整 JSON。修订时只重画需要更改的图片并更新对应文件。没有生图工具时不编造编号，不用大段文字顶替图片。
"""


def revision(raw, folder):
    """Image-only revisions count even when the AI reuses the same JSON."""
    digest = sha256(raw)
    for ref in REFS:
        if ('"'+ref+'"').encode() not in raw:
            continue
        try:
            info = (folder / (ref+'.png')).lstat()
        except OSError:
            continue
        digest.update(repr((ref, info.st_ino, info.st_size, info.st_mtime_ns)).encode())
    return digest.digest()


def load(ref, folder, root, *, card=False):
    if ref not in REFS:
        raise Problem('配图编号无效。')
    path = folder / (ref+'.png')
    try:
        info = path.lstat()
        if (path.is_symlink() or not path.is_file() or info.st_nlink != 1
                or path.resolve() != folder.resolve() / path.name or info.st_size > LIMIT):
            raise ValueError()
        with path.open('rb') as stream:
            raw = stream.read(LIMIT+1)
        if not raw or len(raw) != info.st_size:
            raise ValueError()
        with Image.open(BytesIO(raw)) as im:
            if (im.format != 'PNG' or im.is_animated or im.width*im.height > 24_000_000
                    or min(im.size) < 240 or max(im.size) < 720):
                raise ValueError()
            if card and not (im.width >= 900 and 1.9 <= im.width/im.height <= 2.7):
                raise Problem('活动信息图需要清晰的横版成图。')
            im.verify()
        with Image.open(BytesIO(raw)) as im:
            im.thumbnail((300,300))
            if im.mode in ('RGBA','LA') and im.getchannel('A').getbbox() is None:
                raise ValueError()
            if all(a==b for a,b in im.convert('RGB').getextrema()):
                raise ValueError()
        photo = prepare_image(raw,root/'artwork',name=ref)
    except Problem:
        raise
    except (OSError,ValueError,Image.DecompressionBombError,SyntaxError):
        raise Problem('AI 配图尚未完整交付，请在原会话中完成配图。') from None
    return dict(photo, label='AI 配图 '+ref)


def attach(result, photos, folder, root, key, fields):
    assigned = {k:v for k,v in photos.items() if k not in REFS}
    for code, entries in result['sections'].items():
        label = fields[code][1]
        card = key=='lf1' and code=='b1'
        if card and len(entries)>1:
            raise Problem('「活动信息」需要一张横版信息图。')
        for row in entries:
            ref = row['image']
            if card and (not ref.startswith(('P','G')) or any(row[k] for k in ('text','heading','caption','url'))):
                raise Problem('「活动信息」请只放本期横版信息图。')
            if ref not in REFS:
                continue
            if ('二维码' in label or '报名' in label or (key,code) in {('lf1','b0'),('qc1','b3')}):
                raise Problem('该位置只能使用有依据的原图。')
            if ref in assigned:
                raise Problem('同一张生成图不能重复使用。')
            assigned[ref] = load(ref,folder,root,card=card)
    return assigned
