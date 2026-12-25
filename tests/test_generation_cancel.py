"""Race a cancellation with real desktop frames, a running child and a late reply."""
from contextlib import contextmanager
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'studio'),str(ROOT)]
import drafting
import generation
from desktop import main


class PipeWindow:
    """The same framed transport used by the WinForms host."""
    def __init__(self):
        self.incoming = Queue()
        self.outgoing = Queue()
        self.stdout = iter(self.incoming.get,None)
        self.stdin = self
        self.buffer = bytearray()

    def poll(self):return None
    def wait(self):return 0
    def flush(self):pass

    def write(self,packet):
        self.buffer.extend(packet[1:-1])
        if packet.startswith(b'!'):
            self.outgoing.put(json.loads(self.buffer))
            self.buffer.clear()

    def request(self,seq,action,**body):
        self.incoming.put(b'!'+json.dumps(dict(id=seq,action=action,body=body)).encode()+b'\n')

    def result(self,seq):
        while True:
            event = self.outgoing.get(timeout=6)
            if event.get('done'):
                assert event['id']==seq and 'failure' not in event,event
                return event['data']


@contextmanager
def running_host(monkeypatch):
    window = PipeWindow()
    space = drafting.Workspace()
    monkeypatch.setattr(main,'workspace',space)
    monkeypatch.setattr(main,'codex_path',lambda:'codex')
    monkeypatch.setattr(drafting.TEXTS,'refresh',lambda **kw:drafting.TEXTS.default)
    reader = threading.Thread(target=main.run_host,args=(window,),daemon=True)
    reader.start()
    try:
        yield window,space
    finally:
        window.incoming.put(None)
        reader.join(timeout=3)
        assert not reader.is_alive()
        space.close()


def body(text):
    return dict(template='yl1',enabled=['b0'],notes=text,agent='codex')


def test_template_clipboard_retry_stays_with_waiting_job(monkeypatch,tmp_path):
    monkeypatch.setattr(main.workbuddy,'INBOX',tmp_path)
    copies=[]
    def copy(phrase):
        copies.append(phrase)
        return dict(copied=len(copies)>1,opened=False)
    monkeypatch.setattr(main.workbuddy,'start',copy)
    def next_desktop(host):
        while True:
            event=host.outgoing.get(timeout=5)
            assert event['id']==1 and not event.get('done'),event
            if 'desktop' in event['data']:
                return event['data']['desktop']
    with running_host(monkeypatch) as (host,space):
        host.request(1,'makeTemplate',sample='活动预告测试',agent='workbuddy')
        first=next_desktop(host)
        assert not first['copied'] and first['phrase']==copies[0]
        assert (Path(first['folder'])/'request.md').is_file()
        host.request(2,'recopyTemplate',target=999)
        assert host.result(2)=={'queued':False}
        host.request(3,'recopyTemplate',target=1)
        events=[host.outgoing.get(timeout=5) for _ in range(2)]
        by_id={e['id']:e['data'] for e in events}
        assert by_id[3]=={'queued':True}
        assert by_id[1]['desktop']==dict(first,copied=True)
        assert copies==[first['phrase']]*2
        host.request(4,'cancel',target=1)
        assert host.result(1)==host.result(4)=={'cancelled':True}
        host.request(5,'recopyTemplate',target=1)
        assert host.result(5)=={'queued':False}


def reply(text):
    return dict(title='预告',summary='',notices=[],sections={
        'b0':[dict(heading='',text=text,image='',caption='',url='')]})


def test_only_review_generation_requests_shared_text(monkeypatch):
    calls=[]
    def refresh(force):
        calls.append(force)
        return drafting.TEXTS.default
    monkeypatch.setattr(main,'codex_path',lambda:'codex')
    monkeypatch.setattr(drafting.TEXTS,'refresh',refresh)
    monkeypatch.setattr(main.workspace,'generate',lambda data,notify,config:config)
    for key,edition in drafting.TEXTS.default['templates'].items():
        calls.clear()
        data=dict(body('活动材料'),template=key,rules='共享写稿规则')
        config=main.dispatch('generate',data,lambda *args,**kwargs:None)
        assert calls==([True] if edition['type']=='回顾' else [])
        assert config['rules']==data['rules']


def test_cancel_keeps_committed_draft_and_ignores_late_writer(monkeypatch):
    entered,release,closed = threading.Event(),threading.Event(),threading.Event()
    original_close = drafting.Draft.close
    def close(draft):
        original_close(draft)
        if draft.source=='中途取消':
            closed.set()
    monkeypatch.setattr(drafting.Draft,'close',close)
    def writer(root,request,*args):
        if '中途取消' in request:
            entered.set()
            assert release.wait(8)
            return reply('迟到的回稿')
        return reply('更新内容' if '重试写稿' in request else '保留的初稿')
    monkeypatch.setattr(drafting,'write',writer)
    with running_host(monkeypatch) as (host,space):
        host.request(1,'generate',**body('初稿'))
        first=host.result(1)
        host.request(2,'generate',**body('中途取消'))
        assert entered.wait(5)
        try:
            host.request(3,'cancel',target=1)
            assert not host.result(3)['cancelled']
            host.request(4,'cancel',target=2)
            assert host.result(2)==host.result(4)=={'cancelled':True}
            assert space.drafts['yl1'].key==first['key']
            host.request(5,'generate',**body('重试写稿'))
            latest=host.result(5)
            assert '更新内容' in latest['layout']
        finally:
            release.set()
        assert closed.wait(4)
        assert space.drafts['yl1'].key==latest['key']
        host.request(6,'cancel',target=2)
        assert not host.result(6)['cancelled']


def test_cancel_stops_only_the_requests_child_and_never_starts_retry(monkeypatch):
    ready,done = threading.Event(),threading.Event()
    child = []
    def writer(root,*args):
        try:
            job=generation.current.get()
            def wait_for_child():
                while not done.wait(.01):
                    with job.lock:
                        if job.child:
                            child.append(job.child)
                            ready.set()
                            return
            threading.Thread(target=wait_for_child,daemon=True).start()
            generation.run([sys.executable,'-c','import time;time.sleep(30)'],input=b'',
                           cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=35)
            return reply('不能提交')
        finally:
            done.set()
    monkeypatch.setattr(drafting,'write',writer)
    with running_host(monkeypatch) as (host,space):
        host.request(10,'generate',**body('生成中'))
        assert ready.wait(5)
        host.request(11,'cancel',target=10)
        assert host.result(10)==host.result(11)=={'cancelled':True}
        assert done.wait(4) and child[0].poll() is not None
        assert not space.drafts


def test_cancel_and_commit_are_mutually_exclusive():
    with generation.Generation() as task:
        assert task.cancel()
        with pytest.raises(generation.Cancelled):
            task.finish()
        with pytest.raises(generation.Cancelled):
            generation.run(['never-start-this'],input=b'',timeout=1)
    with generation.Generation() as task:
        task.finish()
        assert not task.cancel()
