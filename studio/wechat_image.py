"""Decode static WXGF pictures dragged out of WeChat. Never open paths or URLs from a drop."""
import re
import shutil
import subprocess
from struct import unpack_from


def _ffmpeg():
    try:
        # PyInstaller's imageio_ffmpeg hook includes the platform's standalone executable.
        from imageio_ffmpeg import get_ffmpeg_exe
    except ImportError:
        return shutil.which('ffmpeg')
    return get_ffmpeg_exe()


def decode_picture(data):
    # WeChat also gives ordinary PNG/JPEG/WebP files the .wxpic suffix.
    if not data.startswith(b'wxgf'):
        return data
    if len(data) < 15 or not 11 <= data[4] < len(data):
        raise ValueError('微信图片头不完整')
    width, height = unpack_from('>HH', data, 7)
    if not width or not height or width * height > 40_000_000:
        raise ValueError('微信图片尺寸无效或超过 4000 万像素')

    # Extra header lengths vary. A big-endian partition size immediately precedes
    # the HEVC Annex B VPS. Exclude WXGF's trailing metadata from the decoder.
    vps = re.compile(rb'\x00\x00\x00?\x01\x40\x01')
    start = vps.search(data, data[4] + 4)
    if not start:
        raise ValueError('未找到微信图片数据')
    offset = start.start()
    length = unpack_from('>I', data, offset - 4)[0]
    end = offset + length
    if length < 6 or end > len(data):
        raise ValueError('微信图片数据不完整')
    if vps.search(data, start.end()) or data[end:] and not data.startswith(b'\x75\xf0\xd3\x3c', end):
        raise ValueError('暂不支持多帧微信图片，请用微信另存为 GIF 或 PNG 后拖入')
    try:
        exe = _ffmpeg()
        if not exe:
            raise RuntimeError
        # HEVC pads odd dimensions. Crop back to the exact dimensions in the header.
        result = subprocess.run([
            exe, '-nostdin', '-hide_banner', '-v', 'error', '-xerror',
            '-max_pixels', '42000000', '-threads', '1', '-protocol_whitelist', 'pipe',
            '-f', 'hevc', '-i', 'pipe:0', '-frames:v', '1',
            '-vf', f'crop={width}:{height}:0:0:exact=1', '-threads', '1',
            '-c:v', 'png', '-compression_level', '3', '-f', 'image2pipe', 'pipe:1',
        ], input=data[offset:end], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=20)
    except (RuntimeError, OSError) as exc:
        raise ValueError('无法启动微信图片解码器') from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError('微信图片解码超时') from exc
    if result.returncode or not result.stdout:
        raise ValueError('微信图片解码失败，请检查文件是否完整')
    return result.stdout
