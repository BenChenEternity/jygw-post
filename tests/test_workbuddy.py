"""Offline checks for selecting and invoking one writer without using a real account."""
from pathlib import Path
import base64
import json
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'web'), str(ROOT)]
import author
import server
import workbuddy


def sample(image=''):
    item = dict(heading='', text='介绍', image=image, caption='', url='')
    return dict(title='示例', summary='测试', sections={'b0': [item]}, notices=[])


def response(event):
    return subprocess.CompletedProcess([], 0, json.dumps({'type': 'result', **event}).encode(), b'')


def test_writer_payload_and_structured_reply(monkeypatch, tmp_path):
    sheet = tmp_path / 'sheet.jpg'
    sheet.write_bytes(b'jpeg')
    shape = author.schema({'b0': []}, {'P1': {}})
    monkeypatch.setattr(workbuddy, 'workbuddy_command', lambda: ['node', 'test'])

    def run(command, **options):
        assert command[command.index('--tools') + 1] == ''
        assert '--strict-mcp-config' in command and '--no-session-persistence' in command
        assert options['cwd'] == tmp_path and not options.get('shell')
        assert '材料' not in ' '.join(command)
        data = json.loads(options['input'])['message']['content']
        assert '材料' in data[0]['text'] and data[1]['type'] == 'image'
        assert base64.b64decode(data[1]['source']['data']) == b'jpeg'
        return response({'subtype': 'success', 'result': '```json\n' + json.dumps(sample('P1')) + '\n```'})

    monkeypatch.setattr(workbuddy.subprocess, 'run', run)
    assert workbuddy.write_workbuddy(tmp_path, '材料', shape, [sheet]) == sample('P1')
    assert workbuddy.decode_output(response({'structured_output': sample()}), shape) == sample()


def test_writer_rejects_errors_and_wrong_sections():
    shape = author.schema({'b0': []}, {})
    for bad in (sample('P99'), dict(sample(), sections={'b1': []}), {}, '正文'):
        with pytest.raises(author.Problem, match='格式'):
            workbuddy.decode_output(response({'result': bad}), shape)
    with pytest.raises(author.Problem, match='登录') as exc:
        workbuddy.decode_output(response({'is_error': True, 'errors': ['Authentication required. private text']}), shape)
    assert 'private text' not in str(exc.value)


@pytest.mark.parametrize('key', ['codex', 'workbuddy', None])
def test_routes_to_only_selected_writer(monkeypatch, key):
    calls = []
    def writer(engine):
        def invoke(*args):
            calls.append(engine)
            return sample()
        return invoke
    monkeypatch.setattr(server, 'write_workbuddy', writer('workbuddy'))
    monkeypatch.setattr(server, 'write', writer('codex'))
    def mock_save(plan, photos, notify, client):
        assert plan['title'] == '示例' and client.enter_result == 'fake'
        return 'https://xiumi.us/studio/v5#/paper/for/12345/cube/0'
    monkeypatch.setattr(server, 'save', mock_save)
    from contextlib import nullcontext
    events = []
    data = dict(template='yl1', notes='测试', enabled=['b0'])
    if key is not None:
        data['agent'] = key
    server.stream_job(data, lambda msg, **event: events.append((msg, event)),
                      credentials=lambda: None, client_factory=lambda *a, **kw: nullcontext('fake'))
    assert calls == [key or 'codex']
    assert any(server.AGENTS[key or 'codex'] in msg for msg, _ in events)
    assert events[-1][1]['verified']


def test_no_fallback_when_workbuddy_fails(monkeypatch):
    def fail(*args):
        raise author.Problem('未认证')
    monkeypatch.setattr(server, 'write_workbuddy', fail)
    monkeypatch.setattr(server, 'write', lambda *a: pytest.fail('unexpected fallback'))
    data = dict(template='yl1', notes='测试', enabled=['b0'], agent='workbuddy')
    with pytest.raises(author.Problem, match='未认证'):
        server.stream_job(data, lambda *a, **kw: None, credentials=lambda: pytest.fail('unexpected save'))
    for bad in ['other.exe', None, [], {}]:
        with pytest.raises(author.Problem, match='请选择'):
            server.selected_agent(dict(agent=bad))


def test_project_cli_is_preferred(tmp_path, monkeypatch):
    cli = tmp_path / 'bin/codebuddy'
    cli.parent.mkdir()
    cli.touch()
    monkeypatch.delenv('JYGW_WORKBUDDY', raising=False)
    monkeypatch.setattr(workbuddy, 'PROJECT_CLI', cli)
    monkeypatch.setattr(workbuddy.shutil, 'which', lambda name: 'node')
    assert workbuddy.workbuddy_command()[-1] == str(cli)
