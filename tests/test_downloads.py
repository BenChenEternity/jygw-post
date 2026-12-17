"""Offline packaging and portable skill handoff tests."""
import base64
import io
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'web'), str(ROOT)]
import author
import downloads
import workbuddy


def test_embedded_zip_matches_portable_skill(tmp_path, monkeypatch):
    html = (ROOT / 'docs/index.html').read_text('utf-8')
    data = re.search(r'data:application/zip;base64,([a-zA-Z0-9+/=]+)', html)[1]
    archive = base64.b64decode(data, validate=True)
    assert archive == downloads.skill_zip() == (ROOT / 'docs/jygw-draft.zip').read_bytes()
    with ZipFile(io.BytesIO(archive)) as z:
        assert z.namelist() == ['jygw-draft/SKILL.md']
        assert b'%LOCALAPPDATA%' in z.read(z.namelist()[0])
        z.extractall(tmp_path / 'skills')
    monkeypatch.setattr(workbuddy, 'SKILL', tmp_path / 'skills/jygw-draft/SKILL.md')
    monkeypatch.setattr(workbuddy, 'INBOX', tmp_path / 'JygwDrafts')
    monkeypatch.setattr(workbuddy, 'desktop_path', lambda: 'WorkBuddy.exe')
    assert workbuddy.skill_kind() == 'portable'
    workbuddy.install()
    assert workbuddy.skill_kind() == 'portable'

    def receive(msg, desktop):
        path = workbuddy.INBOX / desktop['code'] / 'request.md'
        assert path.is_file() and desktop['requestPath'] == path.as_posix()
        assert workbuddy.control(desktop['key'], 'cancel')

    with pytest.raises(author.Problem, match='取消'):
        workbuddy.write_workbuddy(tmp_path, '测试', author.schema({'b0': []}, {}), [], notify=receive)


def test_assistant_runs_from_its_own_archive(tmp_path):
    with ZipFile(ROOT / 'docs/jygw-windows.zip') as z:
        assert z.testzip() is None
        assert 'jygw-windows/首次配置.cmd' in z.namelist()
        assert 'jygw-windows/配置秀米账号.cmd' not in z.namelist()
        assert 'jygw-windows/web/setup_account.py' not in z.namelist()
        assert b'setup_account' not in z.read('jygw-windows/首次配置.cmd')
        assert not any(p.endswith('.dat') or 'storage_state' in p for p in z.namelist())
        assert not any(set(Path(p).parts) & {'.git', '.local', 'output', 'docs', 'tests', '.venv'} for p in z.namelist())
        z.extractall(tmp_path)
    subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c',
                    "import sys;sys.path.insert(0,'web');import server, workbuddy, register_link;from xiumi_writer import session;"
                    "assert b'jygw-draft.zip' in server.PAGE and workbuddy.SOURCE.is_file()"],
                   cwd=tmp_path / 'jygw-windows', check=True)
