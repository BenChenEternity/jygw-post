"""Build every static task, check the ZIP with an independent reader and render native components."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
from finish_task import validate, Problem
from render import render
from shared_text import decode, FILE


@pytest.fixture(scope='module')
def tasks(tmp_path_factory):
    if not shutil.which('node'):
        pytest.skip('Node 20+ is used only for the static ZIP test')
    folder = tmp_path_factory.mktemp('packages')
    page = folder / 'index.html'
    page.write_text(render(decode((ROOT / FILE).read_bytes())), encoding='utf-8')
    Image.new('RGB', (42, 36), 'white').save(folder / 'image.png')
    subprocess.run(['node', str(ROOT / 'tests/make_tasks.cjs'), str(page), str(ROOT / FILE)],
                   cwd=folder, check=True)
    assert len(list(folder.glob('*.zip'))) == 10
    return folder


def test_task_roundtrip(tasks, tmp_path):
    for path in tasks.glob('*.zip'):
        folder = tmp_path / path.stem
        folder.mkdir()
        with ZipFile(path) as z:
            assert z.testzip() is None
            assert not any('..' in name for name in z.namelist())
            assert z.read('fixed/396e4f4a.gif') == (ROOT / 'frontend/assets/396e4f4a.gif').read_bytes()
            assert z.read('sources/S002.png') == (tasks / 'image.png').read_bytes()
            assert z.read('sources/S001.txt').decode().startswith('**测试**')
            task = json.loads(z.read('task.json'))
            result = json.loads(z.read('result-template.json'))
            assert task['notes'] == '用户写稿备注'
            assert 'TASK.md' in z.namelist() and 'writing-rules.md' in z.namelist()
            if path.stem == 'yl1':
                assert 'credit' not in result['sections'] and 'b0' not in result['sections']
                assert not any(r['kind'] == 'credit' for r in task['layout'])
        result['title'] = '临时测试'
        for key, rows in result['sections'].items():
            if key != 'credit':
                rows.append(dict(heading='说明', text='活动测试', image='S002', url='https://example.org/a'))
        out = folder / 'result.json'
        out.write_text(json.dumps(result), 'utf-8')
        plan, photos = validate(path, out, folder)
        assert 'S002' in photos and plan['key'] == path.stem
        if path.stem == 'yl1':
            assert any(b.get('text') == '自定义前言' and b['runs'][0]['style'] for b in plan['flow'])
            assert not any(b['kind'] == 'credit' for b in plan['flow'])
        if path.stem == 'lf1':
            assert task['accent'] == plan['color'] == '#966a1b'


def test_reject_wrong_task_or_disabled_section(tasks, tmp_path):
    path = tasks / 'yl1.zip'
    out = tmp_path / 'result.json'
    with ZipFile(path) as z:
        result = json.loads(z.read('result-template.json'))
    result['sections']['credit'] = []
    out.write_text(json.dumps(result), 'utf-8')
    with pytest.raises(Problem, match='模块'):
        validate(path, out, tmp_path)
    result['taskId'] = 'abc'
    out.write_text(json.dumps(result), 'utf-8')
    with pytest.raises(Problem, match='不匹配'):
        validate(path, out, tmp_path)
