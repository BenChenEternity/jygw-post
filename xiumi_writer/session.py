"""Reuse only the official editor's cookies from the assistant's isolated browser."""
import json
import os
import tempfile
from pathlib import Path
import time

from .config import _protect, session_path


_MAGIC = b'JYGW-XIUMI-SESSION-1\n'
_LIMIT = 1024 * 1024


def editor_cookies(cookies):
    if not isinstance(cookies, list):
        return []
    now = time.time()
    result = []
    for item in cookies:
        if not isinstance(item, dict) or item.get('domain') not in ('xiumi.us', '.xiumi.us'):
            continue
        if not all(isinstance(item.get(k), str) for k in ('name', 'value', 'path')):
            continue
        expires = item.get('expires', -1)
        if not isinstance(expires, (float, int)) or (expires != -1 and expires <= now):
            continue
        result.append(item)
    return result


def load():
    path = session_path()
    try:
        if path.stat().st_size > _LIMIT:
            return []
        encrypted = path.read_bytes()
        if not encrypted.startswith(_MAGIC):
            return []
        payload = _protect(encrypted[len(_MAGIC):], decrypt=True)
        return editor_cookies(json.loads(payload))
    except (ValueError, OSError, RuntimeError, RecursionError):
        # A different Windows user, a damaged file or no file means interactive sign-in.
        return []


def remember(cookies):
    cookies = editor_cookies(cookies)
    if not cookies:
        return False
    payload = json.dumps(cookies, ensure_ascii=False, allow_nan=False).encode('utf-8')
    encrypted = _MAGIC + _protect(payload)
    if len(encrypted) > _LIMIT:
        return False
    target = session_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # The temporary file also contains only protected data. Never write a Playwright state file.
    file = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    try:
        with file:
            file.write(encrypted)
        os.replace(file.name, target)
    finally:
        Path(file.name).unlink(missing_ok=True)
    return True


def forget():
    session_path().unlink(missing_ok=True)
