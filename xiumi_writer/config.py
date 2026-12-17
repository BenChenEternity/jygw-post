from pathlib import Path
import ctypes
import os
import re
import sys
from urllib.parse import urlsplit


def session_path() -> Path:
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    return base / 'JYGWPost' / 'xiumi-session.dat'


def normalize_job_filter_keywords(values: list[str] | tuple[str, ...]) -> list[str]:
    if not isinstance(values, (list, tuple)) or any(not isinstance(value, str) for value in values):
        raise ValueError('内容过滤关键词应是文本列表。')
    keywords, seen = [], set()
    for value in values:
        value = value.strip()
        if value and value.casefold() not in seen:
            keywords.append(value)
            seen.add(value.casefold())
    return keywords


def _protect(data: bytes, *, decrypt: bool = False) -> bytes:
    if sys.platform != 'win32':
        raise RuntimeError('保存登录状态需要 Windows 数据保护服务。')

    class DataBlob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_byte))]

    source_buffer = ctypes.create_string_buffer(data)
    source = DataBlob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_byte)))
    result = DataBlob()
    crypt = ctypes.windll.crypt32
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = ([ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
                          ctypes.POINTER(DataBlob)])
    function.restype = ctypes.c_int
    # UI is forbidden so a background draft never waits on a system dialog.
    if not function(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(result)):
        raise OSError('Windows 无法读取或保存秀米登录状态，请检查当前用户权限。')
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        local_free = ctypes.windll.kernel32.LocalFree
        local_free.argtypes = [ctypes.c_void_p]
        local_free.restype = ctypes.c_void_p
        local_free(ctypes.cast(result.data, ctypes.c_void_p))


def parse_template_url(url: str) -> tuple[int, int]:
    try:
        parsed = urlsplit(url.strip())
        valid_origin = (parsed.scheme == 'https' and parsed.hostname == 'xiumi.us'
                        and parsed.port in (None, 443) and not parsed.username
                        and not parsed.password and parsed.path.rstrip('/') == '/studio/v5')
        match = re.fullmatch(r'/paper/for/([1-9]\d*)/cube/(\d+)', parsed.fragment)
        if valid_origin and match:
            return int(match[1]), int(match[2])
    except ValueError:
        pass
    raise ValueError('请输入有效的秀米模板编辑链接，例如 https://xiumi.us/studio/v5#/paper/for/724511023/cube/0')
