import sys
import json

import pytest

from xiumi_writer.config import Credentials, load_credentials, parse_template_url, save_credentials


def test_credentials_do_not_show_secrets_in_repr():
    credentials = Credentials('user@example.com', ' pass word ')
    assert 'user@example.com' not in repr(credentials)
    assert 'pass word' not in repr(credentials)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows DPAPI required')
def test_encrypted_credentials_round_trip(tmp_path):
    path = tmp_path / 'account.dat'
    original = Credentials('user@example.com', ' pass word ')
    save_credentials(original, path)
    assert path.read_bytes().startswith(b'XIUMI-DPAPI-v1\n')
    assert original.password.encode() not in path.read_bytes()
    assert load_credentials(path) == original


@pytest.mark.parametrize('value', [b'', b'name\n', b'name\npassword',
                                 '\ufeff账号\n密码'.encode('utf-8'), '账号\n密码'.encode('gb18030')])
def test_plaintext_credentials_are_never_accepted(tmp_path, value):
    p = tmp_path / 'legacy.txt'
    p.write_bytes(value)
    with pytest.raises(ValueError, match='本机加密格式'):
        load_credentials(p)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows DPAPI required')
def test_default_account_uses_local_encrypted_settings(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'credentials_path', lambda: tmp_path / 'credentials.dat')
    with pytest.raises(ValueError, match='配置秀米账号'):
        load_credentials()
    expected = Credentials('user@example.com', ' encrypted password ')
    save_credentials(expected)
    assert load_credentials() == expected


def test_template_url_accepts_exact_xiumi_editor():
    assert parse_template_url('https://xiumi.us/studio/v5#/paper/for/724511023/cube/0') == (724511023, 0)


@pytest.mark.parametrize('url', [
    'https://xiumi.us.evil.test/studio/v5#/paper/for/1/cube/0',
    'https://evil.test/?x=xiumi.us',
    'https://user:password@xiumi.us/studio/v5#/paper/for/1/cube/0',
    'http://xiumi.us/studio/v5#/paper/for/1/cube/0',
    'https://xiumi.us/studio/v5#/paper/for/new/cube/0',
    'https://xiumi.us:444/studio/v5#/paper/for/1/cube/0',
])
def test_template_url_rejects_other_origins_and_invalid_routes(url):
    with pytest.raises(ValueError):
        parse_template_url(url)


ARTICLE = 'https://xiumi.us/studio/v5#/paper/for/123/cube/0'
JOBS = 'https://xiumi.us/studio/v5#/paper/for/456/cube/0'
OTHER = 'https://xiumi.us/studio/v5#/paper/for/789/cube/0'


def test_portable_configuration_round_trip_between_hosts(tmp_path, monkeypatch):
    from xiumi_writer import config
    host = [tmp_path / 'host_a']
    monkeypatch.setattr(config, 'credentials_path', lambda: host[0] / 'credentials.dat')
    config.save_template_url(ARTICLE)
    config.save_template_url(JOBS, 'job_template_url')
    config.save_template_url('private-value', 'password')
    config.credentials_path().write_bytes(b'host-a-encrypted-account')
    exported = config.export_settings(tmp_path / 'transfer.json')
    payload = json.loads(exported.read_text(encoding='utf-8'))
    assert payload == {'app': 'JYGWPost', 'version': 1,
                       'settings': {'template_url': ARTICLE, 'job_template_url': JOBS}}
    assert 'private-value' not in exported.read_text(encoding='utf-8')
    host[0] = tmp_path / 'host_b'
    host[0].mkdir()
    config.credentials_path().write_bytes(b'host-b-encrypted-account')
    config.save_template_url('preserve-me', 'future_option')
    updates = config.import_settings(exported)
    assert updates == {'template_url': ARTICLE, 'job_template_url': JOBS}
    assert config.load_template_url() == ARTICLE
    assert config.load_template_url('job_template_url') == JOBS
    assert config.load_template_url('future_option') == 'preserve-me'
    assert config.credentials_path().read_bytes() == b'host-b-encrypted-account'


def test_partial_plain_json_import_retains_latest_ui_value_and_unknown_local_keys(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.save_template_url(OTHER)
    config.save_template_url(OTHER, 'job_template_url')
    config.save_template_url('local-option', 'other')
    source = tmp_path / 'partial.json'
    source.write_text(json.dumps({'template_url': '  ' + ARTICLE + '  ', 'password': 'do-not-import'}),
                      encoding='utf-8-sig')
    updates = config.import_settings(source, {'template_url': OTHER, 'job_template_url': JOBS})
    assert updates == {'template_url': ARTICLE}
    saved = json.loads(config.settings_path().read_text(encoding='utf-8'))
    assert saved == {'template_url': ARTICLE, 'job_template_url': JOBS, 'other': 'local-option'}


def test_blank_values_clear_urls_and_export_includes_current_unsaved_form(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.save_template_url(OTHER)
    config.save_template_url(OTHER, 'job_template_url')
    exported = config.export_settings(tmp_path / 'transfer.json', {'template_url': ARTICLE, 'job_template_url': ''})
    assert json.loads(exported.read_text(encoding='utf-8'))['settings'] == {'template_url': ARTICLE, 'job_template_url': ''}
    config.import_settings(exported)
    assert config.load_template_url() == ARTICLE
    assert config.load_template_url('job_template_url') == ''


@pytest.mark.parametrize('payload', [
    'not json', '[]', '{}', '{"template_url": 123}',
    '{"template_url": "https://evil.test"}',
    json.dumps({'template_url': ARTICLE, 'job_template_url': 'bad'}),
    json.dumps({'app': 'OtherApp', 'version': 1, 'settings': {'template_url': ARTICLE}}),
    json.dumps({'app': 'JYGWPost', 'version': 2, 'settings': {'template_url': ARTICLE}}),
    json.dumps({'app': 'JYGWPost', 'version': True, 'settings': {'template_url': ARTICLE}}),
    json.dumps({'app': 'JYGWPost', 'version': 1, 'settings': []}),
])
def test_invalid_import_is_rejected_without_modifying_local_settings(tmp_path, monkeypatch, payload):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.save_template_url(OTHER)
    before = config.settings_path().read_bytes()
    source = tmp_path / 'invalid.json'
    source.write_text(payload, encoding='utf-8')
    with pytest.raises(ValueError):
        config.import_settings(source)
    assert config.settings_path().read_bytes() == before


def test_valid_import_repairs_corrupted_settings(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.settings_path().write_text('{broken', encoding='utf-8')
    source = tmp_path / 'backup.json'
    source.write_text(json.dumps({'template_url': ARTICLE}), encoding='utf-8')
    config.import_settings(source)
    assert config.load_template_url() == ARTICLE


def test_failed_atomic_import_keeps_previous_settings(tmp_path, monkeypatch):
    from pathlib import Path
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.save_template_url(OTHER)
    before = config.settings_path().read_bytes()
    source = tmp_path / 'backup.json'
    source.write_text(json.dumps({'template_url': ARTICLE}), encoding='utf-8')

    def fail_replace(*args):
        raise OSError('file in use')

    monkeypatch.setattr(Path, 'replace', fail_replace)
    with pytest.raises(OSError):
        config.import_settings(source)
    assert config.settings_path().read_bytes() == before


def test_export_cannot_overwrite_software_storage(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'credentials_path', lambda: tmp_path / 'credentials.dat')
    config.save_template_url(ARTICLE)
    config.credentials_path().write_bytes(b'encrypted-account')
    for destination in (config.settings_path(), config.credentials_path()):
        before = destination.read_bytes()
        with pytest.raises(ValueError):
            config.export_settings(destination)
        assert destination.read_bytes() == before


def test_keyword_defaults_custom_values_and_empty_list_persist(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    assert config.load_job_filter_keywords() == ['国防', '军工']
    config.save_template_url(ARTICLE)
    assert config.load_job_filter_keywords() == ['国防', '军工']
    saved = config.save_job_filter_keywords([' 国防 ', '军工', '', 'Campus', 'campus'])
    assert saved == ['国防', '军工', 'Campus']
    assert config.load_job_filter_keywords() == saved
    assert config.load_template_url() == ARTICLE
    config.save_template_url(JOBS, 'job_template_url')
    assert config.load_job_filter_keywords() == saved
    config.save_job_filter_keywords([])
    assert config.load_job_filter_keywords() == []
    assert json.loads(config.settings_path().read_text(encoding='utf-8'))['job_filter_keywords'] == []


@pytest.mark.parametrize('values', ['国防', None, [123], ['国防', None]])
def test_invalid_keyword_settings_do_not_overwrite_valid_values(tmp_path, monkeypatch, values):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.save_job_filter_keywords(['自定义'])
    before = config.settings_path().read_bytes()
    with pytest.raises(ValueError, match='文本列表'):
        config.save_job_filter_keywords(values)
    assert config.settings_path().read_bytes() == before


def test_keyword_settings_survive_template_configuration_import(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'local.json')
    config.save_job_filter_keywords(['自定义'])
    source = tmp_path / 'templates.json'
    source.write_text(json.dumps({'template_url': ARTICLE}), encoding='utf-8')
    config.import_settings(source)
    assert config.load_job_filter_keywords() == ['自定义']
