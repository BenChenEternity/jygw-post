from dataclasses import dataclass, field
from pathlib import Path
import ctypes
import json
import os
import re
import sys
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Credentials:
    username: str = field(repr=False)
    password: str = field(repr=False)


_MAGIC = b'XIUMI-DPAPI-v1\n'
_PORTABLE_FIELDS = {'template_url': '推文模板链接', 'job_template_url': '就业资讯模板链接'}
_CONFIG_APP = 'JYGWPost'
_CONFIG_VERSION = 1
DEFAULT_JOB_FILTER_KEYWORDS = ('国防', '军工')


def credentials_path() -> Path:
    """Keep app settings in the current Windows user's application data."""
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    return base / 'JYGWPost' / 'credentials.dat'


def settings_path() -> Path:
    return credentials_path().with_name('settings.json')


def _read_settings() -> dict:
    path = settings_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (ValueError, UnicodeError):
        raise ValueError('无法读取保存的配置，请导入有效的配置文件或重新填写。') from None


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def _portable_values(data: dict) -> dict:
    result = {}
    for key, label in _PORTABLE_FIELDS.items():
        if key not in data:
            continue
        value = data[key]
        if not isinstance(value, str):
            raise ValueError(f'{label}必须是文本。')
        value = value.strip()
        if value:
            try:
                parse_template_url(value)
            except ValueError:
                raise ValueError(f'{label}不是有效的秀米模板编辑链接。') from None
        result[key] = value
    if not result:
        raise ValueError('文件中没有可导入的模板链接配置。')
    return result


def export_settings(path: str | Path, current_values: dict | None = None) -> Path:
    """Write a portable, versioned JSON containing explicitly migratable fields."""
    path = Path(path)
    if path.resolve() in (settings_path().resolve(), credentials_path().resolve()):
        raise ValueError('请选择其他导出位置，不能覆盖软件自身的设置文件。')
    values = current_values if current_values is not None else _read_settings()
    # Include blank values as well: importing a full export can clear an old URL.
    values = {key: values.get(key, '') for key in _PORTABLE_FIELDS}
    payload = {'app': _CONFIG_APP, 'version': _CONFIG_VERSION, 'settings': _portable_values(values)}
    _write_json(path, payload)
    return path


def import_settings(path: str | Path, current_values: dict | None = None) -> dict:
    """Validate the entire import before atomically merging it into local settings.

    Accept exported envelopes and the existing plain settings.json format.
    Credentials and unrelated JSON fields are never imported or exported.
    """
    try:
        payload = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeError):
        raise ValueError('配置文件不是有效的 UTF-8 JSON，请选择软件导出的配置文件。') from None
    if not isinstance(payload, dict):
        raise ValueError('配置文件内容应是一个 JSON 对象。')
    if 'settings' in payload:
        if payload.get('app') != _CONFIG_APP:
            raise ValueError('这不是秀米推文助手的配置文件。')
        if type(payload.get('version')) is not int or payload['version'] != _CONFIG_VERSION:
            raise ValueError('不支持该配置文件版本，请使用当前版本的软件重新导出。')
        data = payload['settings']
        if not isinstance(data, dict):
            raise ValueError('配置文件中的 settings 应是一个 JSON 对象。')
    else:
        data = payload
    updates = _portable_values(data)
    try:
        existing = _read_settings()
    except ValueError:
        existing = {}  # A valid backup can repair an unreadable settings file.
    if current_values is not None:
        for key in _PORTABLE_FIELDS:
            if key in current_values:
                value = current_values[key]
                if not isinstance(value, str):
                    raise ValueError('当前模板配置应为文本。')
                existing[key] = value.strip()
    existing.update(updates)
    _write_json(settings_path(), existing)
    return updates


def load_template_url(key: str = 'template_url') -> str:
    path = settings_path()
    if not path.is_file():
        return ''
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        value = data.get(key, '')
        if not isinstance(value, str):
            raise ValueError
        return value
    except (ValueError, AttributeError, UnicodeError):
        raise ValueError('无法读取保存的秀米模板路径，请重新填写。') from None


def save_template_url(value: str, key: str = 'template_url') -> None:
    path = settings_path()
    try:
        data = _read_settings()
    except ValueError:
        data = {}
    data[key] = value.strip()
    _write_json(path, data)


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


def load_job_filter_keywords() -> list[str]:
    data = _read_settings()
    return normalize_job_filter_keywords(data.get('job_filter_keywords', DEFAULT_JOB_FILTER_KEYWORDS))


def save_job_filter_keywords(values: list[str]) -> list[str]:
    keywords = normalize_job_filter_keywords(values)
    data = _read_settings()
    data['job_filter_keywords'] = keywords
    _write_json(settings_path(), data)
    return keywords


def _protect(data: bytes, *, decrypt: bool = False) -> bytes:
    if sys.platform != 'win32':
        raise RuntimeError('账号持久化需要 Windows 数据保护服务。')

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
    # UI is forbidden so an unattended publish never waits on a system dialog.
    if not function(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(result)):
        raise OSError('Windows 无法读取或保存秀米账号，请检查当前用户权限。')
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        local_free = ctypes.windll.kernel32.LocalFree
        local_free.argtypes = [ctypes.c_void_p]
        local_free.restype = ctypes.c_void_p
        local_free(ctypes.cast(result.data, ctypes.c_void_p))


def save_credentials(credentials: Credentials, path: str | Path | None = None) -> Path:
    if not credentials.username.strip() or not credentials.password:
        raise ValueError('请填写完整的秀米账号和密码。')
    destination = Path(path) if path is not None else credentials_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({'username': credentials.username.strip(), 'password': credentials.password},
                         ensure_ascii=False).encode('utf-8')
    temporary = destination.with_name(destination.name + '.tmp')
    temporary.write_bytes(_MAGIC + _protect(payload))
    temporary.replace(destination)
    return destination


def load_credentials(path: str | Path | None = None) -> Credentials:
    path = Path(path) if path is not None else credentials_path()
    if not path.is_file():
        raise ValueError('尚未保存秀米账号，请先运行「配置秀米账号.cmd」。')
    raw = path.read_bytes()
    if not raw.startswith(_MAGIC):
        raise ValueError('账号设置必须是本机加密格式，请运行「配置秀米账号.cmd」重新保存。')
    try:
        data = json.loads(_protect(raw[len(_MAGIC):], decrypt=True).decode('utf-8'))
        username, password = data['username'], data['password']
        if not isinstance(username, str) or not isinstance(password, str) or not username.strip() or not password:
            raise ValueError
        return Credentials(username, password)
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        raise ValueError('无法读取保存的秀米账号，请在设置中重新填写。') from None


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
