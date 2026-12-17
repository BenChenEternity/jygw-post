"""Plan library reuse and capacity before uploading any new files."""

import hashlib
from pathlib import Path


def plan_uploads(blocks, library, *, used, maximum):
    by_hash = {a.get('hash_value'): a for a in library if a.get('asset_id') and a.get('target_uri')}
    existing, pending, scheduled = {}, [], set()
    for block in blocks:
        if block['kind'] != 'image':
            continue
        digest = hashlib.md5(Path(block['path']).read_bytes()).hexdigest()
        asset = by_hash.get(digest)
        if asset:
            src = asset['target_uri']
            existing[block['path']] = 'https:' + src if src.startswith('//') else src
        elif digest not in scheduled:
            scheduled.add(digest)
            pending.append(block)
    needed = max(0, used + len(pending) - maximum)
    if needed:
        raise ValueError(f'秀米图库容量不足（已用 {used}/{maximum} 张）；本次还需上传 {len(pending)} 张。'
                         f'请在“我的图库”清理至少 {needed} 张不用的图片后重新运行。已有相同图片会自动复用。')
    return existing, pending
