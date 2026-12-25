"""Only generated sessions, isolated temporary directories and a simulated login window."""
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'studio'), str(ROOT)]
from xiumi_writer import browser, session
from xiumi_writer.browser import XiumiBrowser, AutomationError
import drafting


def cookie(domain='xiumi.us', **opts):
    return dict(dict(domain=domain, path='/', name='test', value='synthetic-session-value', expires=-1), **opts)


def test_account_status_only_returns_presence_flags(monkeypatch):
    from desktop import main
    monkeypatch.setattr(main,'available',lambda:dict(codex=True,workbuddy=False))
    for local in ([],[cookie()]):
        monkeypatch.setattr(session,'load',lambda:local)
        assert main.dispatch('accounts',{},print)==dict(xiumiSaved=bool(local),codex=True,workbuddy=False)


@pytest.fixture(autouse=True)
def isolate(monkeypatch,tmp_path):
    monkeypatch.setattr(session,'session_path',lambda:tmp_path/'test-only.dat')


@pytest.mark.skipif(sys.platform != 'win32',reason='Windows data protection')
def test_local_session_is_protected_and_scoped(tmp_path):
    assert not session.load()
    assert session.remember([cookie('.xiumi.us'),cookie('example.org'),cookie('xiumi.us.example.org'),
                             cookie('sub.xiumi.us'), cookie(expires=1)])
    assert list(tmp_path.iterdir()) == [session.session_path()]
    assert b'synthetic-session-value' not in session.session_path().read_bytes()
    assert session.load() == [cookie('.xiumi.us')]
    session.forget()
    assert not session.load() and not session.session_path().exists()


@pytest.mark.parametrize('data',[b'',b'plain',b'XIUMI-DPAPI-v1\nold',session._MAGIC+b'invalid'])
def test_unusable_session_prompts_for_login(data):
    session.session_path().write_bytes(data)
    assert session.load()==[]


def test_failed_replacement_preserves_previous_session(monkeypatch,tmp_path):
    session.session_path().write_bytes(b'previous')
    monkeypatch.setattr(session,'_protect',lambda data: b'test-encrypted')
    monkeypatch.setattr(session.os,'replace',Mock(side_effect=OSError('failed')))
    with pytest.raises(OSError):
        session.remember([cookie()])
    assert session.session_path().read_bytes()==b'previous'
    assert list(tmp_path.iterdir())==[session.session_path()]


def flow(monkeypatch,cached,valid):
    events=[]
    client=XiumiBrowser(headless=True,log=events.append)
    monkeypatch.setattr(session,'load',lambda:[cookie()] if cached else [])
    monkeypatch.setattr(session,'remember',Mock(return_value=True))
    client._start_editor=Mock()
    client._ready=Mock(side_effect=valid)
    client._interactive_login=Mock()
    client._cookies=Mock(return_value=[cookie()])
    return client,events


@pytest.mark.parametrize('cached,ready,windows',[
    (False,[False,True],[True,False]),
    (True,[True],[False]),
    (True,[False,False,True],[False,True,False]),
])
def test_first_time_reuse_and_expiry(monkeypatch,cached,ready,windows):
    client,events=flow(monkeypatch,cached,ready)
    client.login()
    assert [c.kwargs['visible'] for c in client._start_editor.call_args_list]==windows
    assert client._interactive_login.call_count==int(True in windows)
    assert client._ready.call_args.kwargs == {'refresh': True}
    assert client.session_saved and client._logged_in
    assert session.remember.call_count==1
    assert 'synthetic-session-value' not in str(events)


def test_switch_requires_fresh_login_and_success_before_replacing(monkeypatch):
    client,_=flow(monkeypatch,True,[False,False])
    with pytest.raises(AutomationError,match='未确认'):
        client.login(fresh=True)
    assert client._start_editor.call_args_list[0].args==([],)
    assert not session.remember.called


def test_expiry_during_writing_gets_new_login_before_upload(monkeypatch):
    client,_=flow(monkeypatch,True,[True,False,False,True])
    client.login()
    client.login()
    assert client._ready.call_args_list[1].kwargs==dict(refresh=True)
    assert client._interactive_login.call_count==1


def popup_client(monkeypatch,*,url='https://xiumi.us/auth/test',closed=False):
    popup=Mock(url=url)
    popup.is_closed.return_value=closed
    client=XiumiBrowser(log=lambda message:None)
    client.page=Mock(url=browser.EDITOR)
    client.page.is_closed.return_value=False
    client.page.expect_popup.return_value=nullcontext(SimpleNamespace(value=popup))
    client._ready=Mock(return_value=False)
    ticks=iter(range(500))
    monkeypatch.setattr(browser,'time',SimpleNamespace(monotonic=lambda:next(ticks)))
    return client,popup


def test_popup_uses_official_button_without_touching_form(monkeypatch):
    client,popup=popup_client(monkeypatch)
    client._ready.side_effect=[False,True]
    client._interactive_login()
    client.page.get_by_text.assert_called_once_with('登录',exact=True)
    popup.bring_to_front.assert_called_once()
    assert not popup.locator.called and not popup.get_by_placeholder.called


@pytest.mark.parametrize('url', ['http://xiumi.us/auth','https://xiumi.us.other.com/auth','https://xiumi.us@other.com/auth'])
def test_bad_origin_stops_login(monkeypatch,url):
    client,popup=popup_client(monkeypatch,url=url)
    with pytest.raises(AutomationError,match='官方'):
        client._interactive_login()
    assert not popup.bring_to_front.called


def test_popup_cancel_timeout_and_delayed_success(monkeypatch):
    client,_=popup_client(monkeypatch,closed=True)
    with pytest.raises(AutomationError,match='取消'):
        client._interactive_login()
    client,_=popup_client(monkeypatch,closed=True)
    client._ready.side_effect=lambda refresh=False:refresh
    client._interactive_login()
    client,_=popup_client(monkeypatch)
    client._ready.side_effect=lambda refresh=False:(_ for _ in ()).throw(browser.PlaywrightError('anonymous')) if refresh else False
    with pytest.raises(AutomationError,match='5 分钟'):
        client._interactive_login()


def test_login_cancel_keeps_local_preview():
    class Cancelled(nullcontext):
        def __enter__(self):
            return self

        def login(self):
            raise AutomationError('用户已取消登录')
    draft=drafting.Draft()
    draft.plan={'title':'本机预览'}
    draft.version=1
    with pytest.raises(drafting.Problem,match='取消'):
        draft.publish(1,lambda *a,**kw:None,client_factory=lambda **kw:Cancelled())
    assert draft.plan['title']=='本机预览' and draft.saved is None
