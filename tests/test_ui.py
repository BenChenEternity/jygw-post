"""No network, credentials or model access needed for rendering tests."""
from pathlib import Path
import json
import sys

import pytest
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'studio'))
import shared_text
from render import render


def test_previews_and_links_use_the_project_config():
    bundle = shared_text.decode((ROOT / 'config' / 'fixed-text.json').read_bytes())
    html = render(bundle)
    soup = BeautifulSoup(html, 'html.parser')
    assert soup.select_one('#fixedInfo a')['href'] == shared_text.EDIT_URL
    assert shared_text.URL.endswith('/main/config/fixed-text.json')
    assert html.index('id="fixedInfo"') < html.index('id="drop"') < html.index('id="modules"')
    assert len(bundle['templates']) == 10
    assert bundle['revision'] in html
    assert '__SERVICE_TOKEN__' not in html
    assert '本期活动通知' in soup.select_one('#notes')['placeholder']
    assert '单位官网' in soup.select_one('#supplement')['placeholder']
    assert soup.select_one('#send').text=='生成'
    assert soup.select_one('#publish[disabled]').text=='发布到秀米'
    assert '重新复制并打开 WorkBuddy' in html and 'Ctrl+V' in html
    assert 'guestRows' not in html
    assert [n['value'] for n in soup.select('input[name="agent"]')] == ['codex', 'workbuddy']
    assert soup.select_one('input[name="agent"][checked]')['value'] == 'codex'
    assert html.index('name="agent"') < html.index('id="drop"')


def test_config_text_cannot_insert_scripts():
    data = json.loads((ROOT / shared_text.FILE).read_bytes())
    data['版式']['共振回顾']['编者按'] = ['</script><script>unexpected()</script>']
    html = render(shared_text.decode(json.dumps(data).encode()))
    assert '</script><script>unexpected' not in html
    assert len(BeautifulSoup(html, 'html.parser').select('script')) == 1


def test_native_ui_needs_no_browser_service_or_skill():
    html = render(shared_text.decode((ROOT / shared_text.FILE).read_bytes()))
    assert 'window.chrome.webview' in html and 'id="refreshText"' in html
    for obsolete in ('安装排版助手','下载写稿技能','jygw-post://','127.0.0.1','__SERVICE_TOKEN__','/connect','skillTools'):
        assert obsolete not in html


def test_edits_keep_preview_and_only_current_inputs_can_publish(tmp_path):
    """Run the bundled UI with a local stand-in for WebView2's message transport."""
    html = tmp_path / 'index.html'
    html.write_text(render(shared_text.decode((ROOT / shared_text.FILE).read_bytes())),encoding='utf8')
    with sync_playwright() as pw:
        channel = 'msedge' if sys.platform=='win32' else None
        if not channel and not Path(pw.chromium.executable_path).exists():
            pytest.skip('Requires Chromium or Edge for the WebView2 UI test')
        browser = pw.chromium.launch(channel=channel,headless=True)
        p = browser.new_page(viewport={'width':1400,'height':950})
        requests=[]
        remote=json.loads((ROOT / shared_text.FILE).read_bytes())
        remote['版式']['启程预告']['编者按']=['不应显示的远程预告']
        remote['版式']['启程回顾']['前言']=['回顾专用的共享前言']
        def intercept(route):
            requests.append(route.request.url)
            if 'fixed-text.json' in route.request.url:
                return route.fulfill(json=remote,headers={'Access-Control-Allow-Origin':'*'})
            route.abort()
        p.route('https://**/*',intercept)
        p.on('dialog',lambda dialog:dialog.accept())
        p.add_init_script("""
          let listener,frames='';
          localStorage.setItem('pku-me.templates.fixed.v2',JSON.stringify({qc1:{active:'旧版自定义预告'}}));
          window.actions=[];
          window.chrome.webview={
            addEventListener(name,fn){ listener=fn },
            postMessage(packet){
              if(!['+','!'].includes(packet[0]))return;
              frames+=packet.slice(1);
              if(packet[0]==='+')return;
              const {id,action,body}=JSON.parse(frames);
              frames='';
              actions.push(action);
              const reply=(data,failure)=>queueMicrotask(()=>listener({
                data:'!'+JSON.stringify({id,data,failure,done:true})
              }));
              const folder='C:/测试 & 示例/JygwDrafts/AF124389';
              const taskInfo=(kind,copied)=>({code:'AF124389',folder,copied,opened:copied,
                phrase:'请为力工推文工作台完成'+kind+'任务 AF124389。用文件工具读取「'+folder+'/request.md」，写入同目录 reply.json。'});
              if(action==='makeTemplate'){
                window.heldId=id;window.heldReply=reply;
                window.templateStatus=copied=>listener({data:'!'+JSON.stringify({id,data:{
                  message:copied?'模板指令已复制':'自动复制失败',desktop:taskInfo('模板',copied)}})});
                window.templateStatus(false);return;
              }
              if(action==='recopyTemplate'){
                if(body.target!==window.heldId)return reply({queued:false});
                window.templateStatus(true);return reply({queued:true});
              }
              if(action==='tools'){
                if(window.delayCheck){window.resumeCheck=()=>reply({codex:true,workbuddy:true});return}
                return reply({codex:true,workbuddy:true});
              }
              if(action==='accounts')return reply({codex:true,workbuddy:false,xiumiSaved:false});
              if(action==='login'||action==='forget')return reply({message:'操作完成'});
              if(action==='cancel'){
                if(body.target!==window.heldId)return reply({cancelled:false});
                window.heldReply({cancelled:true});
                return reply({cancelled:true});
              }
              if(action==='generate'){
                window.generated=body;
                if(window.hold){
                  window.heldId=id;window.heldReply=reply;
                  listener({data:'!'+JSON.stringify({id,data:{message:'写稿中'}})});
                  return;
                }
                if(body.notes==='失败')return reply(null,'生成失败');
                if(body.agent==='workbuddy')return reply({key:'wb',desktop:taskInfo('写稿',true)});
                return reply({key:'one',version:1,plan:{title:body.notes,sources:[
                  {title:'单位官网',url:'https://university.example/visit',fact:'研究所介绍'}]},
                  layout:'<p>初稿正文</p><img data-asset="P1">',
                  previews:{P1:'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=='}});
              }
              if(action==='refresh'&&window.revision>body.version)
                return reply({version:window.revision,plan:{title:'修订稿'+window.revision},layout:'<p>新版正文</p>',previews:{}});
              if(action==='publish')return reply({verified:false,checking:'https://xiumi.us/studio/v5#/paper/for/12345/cube/0'});
              return reply({});
            }
          };
        """)
        p.goto(html.as_uri())
        p.click('#accounts')
        expect(p.locator('#savedState')).to_have_text('本机未保存登录状态')
        expect(p.locator('#dialog input')).to_have_count(0)
        expect(p.locator('#codexState')).to_have_text('已检测到应用')
        expect(p.locator('#workbuddyState')).to_have_text('未检测到应用')
        p.click('#xiumiLogin')
        expect(p.locator('#savedState')).to_contain_text('已保存登录状态')
        p.click('#xiumiForget')
        expect(p.locator('#savedState')).to_have_text('本机未保存登录状态')
        p.click('#close')
        p.click('#connection')
        p.click('#helpAccounts')
        expect(p.locator('#xiumiLogin')).to_be_visible()
        p.click('#close')
        p.locator('#nav [data-go="qc1"]').click()
        expect(p.locator('#writerName,#profileHint,#markHint,.materialHelp,#modules .mid small')).to_have_count(0)
        expect(p.locator('#modules .lineitem[title]').first).to_be_visible()
        for width in (1400,930,780,390,1400):
            p.set_viewport_size({'width':width,'height':950})
            left=p.locator('#primaryInput').bounding_box()
            right=p.locator('#supplement').bounding_box()
            assert left['x']+left['width'] < right['x']
            assert left['y']==right['y'] and left['height']==right['height']
            assert p.locator('#materials').evaluate("el=>el.scrollWidth===el.clientWidth")
            expect(p.locator('#writerChoice')).to_be_visible()
        notes, paper = p.locator('#notes'), p.locator('#paper')
        send, publish = p.locator('#send'), p.locator('#publish')
        expect(p.locator('#fixedInfo')).to_be_hidden()
        expect(p.locator('#versions')).to_have_count(0)
        expect(paper).to_contain_text('为帮助同学们走出校园')
        expect(paper).not_to_contain_text('旧版自定义预告')
        supplement=p.locator('#supplement')
        supplement.fill('https://example.org/旧报道')
        send.click()
        assert 'generate' not in p.evaluate('window.actions')
        notes.fill('活动初稿')
        p.locator('#clearSupplement').click()
        expect(notes).to_have_value('活动初稿')
        expect(supplement).to_have_value('')
        supplement.fill('https://example.org/旧报道')
        send.click()
        expect(publish).to_be_enabled()
        request=p.evaluate('window.generated')
        assert request['conversation'] and request['supplement']=='https://example.org/旧报道'
        assert request['notes']=='活动初稿' and 'preface' not in request
        assert not any('fixed-text.json' in url for url in requests)
        supplement.fill('https://example.org/changed')
        expect(publish).to_be_disabled()
        supplement.fill('https://example.org/旧报道')
        expect(publish).to_be_enabled()
        before = paper.inner_html()
        assert '初稿正文' in before and 'data:image/gif' in before
        assert 'university.example' not in before
        p.locator('.sources summary').click()
        expect(p.locator('.sources')).to_contain_text('研究所介绍')
        p.locator('.sources button').click()
        assert 'source' in p.evaluate('window.actions')
        notes.fill('活动初稿，调整时间')
        expect(publish).to_be_disabled()
        assert paper.inner_html()==before
        notes.fill('活动初稿')
        expect(publish).to_be_enabled()
        p.locator('#files').set_input_files(dict(name='资料.txt',mimeType='text/plain',buffer=b'abc'))
        expect(publish).to_be_disabled()
        p.locator('[data-remove-file]').click()
        expect(publish).to_be_enabled()
        toggle = p.locator('[data-toggle="block2"]')
        toggle.click()
        expect(publish).to_be_disabled()
        expect(toggle).to_have_attribute('aria-checked','false')
        marks=p.locator('[data-toggle="block3"]')
        expect(marks).to_have_attribute('aria-checked','true')
        marks.click()
        expect(marks).to_have_attribute('aria-checked','false')
        marks.click()
        assert paper.inner_html()==before
        toggle.click()
        expect(publish).to_be_enabled()
        # Cancel before any draft is handed to the host, then immediately retry.
        p.evaluate('window.delayCheck=true')
        send.click()
        expect(send).to_have_text('取消生成')
        send.click()
        expect(send).to_have_text('重新生成')
        expect(p.locator('#status')).to_contain_text('已取消生成')
        expect(publish).to_be_enabled()
        p.evaluate('window.delayCheck=false;window.hold=true')
        send.click()
        expect(p.locator('#status')).to_contain_text('写稿中')
        p.evaluate('window.resumeCheck()')
        expect(send).to_have_text('取消生成')
        expect(publish).to_be_disabled()
        send.click()
        expect(send).to_have_text('重新生成')
        expect(notes).to_have_value('活动初稿')
        expect(publish).to_be_enabled()
        assert paper.inner_html()==before
        assert p.evaluate("window.actions.filter(a=>a==='generate').length")==2
        assert p.evaluate("window.actions.filter(a=>a==='cancel').length")==1
        p.evaluate("window.hold=false;window.heldReply({key:'old',plan:{},version:2,layout:'迟到的稿件'})")
        assert paper.inner_html()==before
        notes.fill('失败')
        send.click()
        expect(p.locator('#status')).to_contain_text('生成失败')
        assert paper.inner_html()==before
        p.locator('#clear').click()
        assert paper.inner_html()==before
        expect(publish).to_be_disabled()
        notes.fill('活动初稿')
        p.locator('#heading [data-go="qc2"]').click()
        expect(p.locator('#refreshText')).to_be_visible()
        expect(p.locator('#prefaceCard')).to_contain_text('回顾专用的共享前言')
        expect(paper).to_contain_text('回顾专用的共享前言')
        assert any('fixed-text.json' in url for url in requests)
        notes.fill('活动回顾')
        send.click()
        expect(publish).to_be_enabled()
        review_preview=paper.inner_html()
        p.locator('#versions').click()
        p.locator('#wording').fill('修改编者按')
        p.locator('#replace').click()
        expect(publish).to_be_disabled()
        assert paper.inner_html()==review_preview
        p.locator('#heading [data-go="qc1"]').click()
        expect(p.locator('#fixedInfo')).to_be_hidden()
        assert p.evaluate("currentText()===originalTemplates.qc1.text")
        assert paper.inner_html()==before
        p.locator('label:has([value=workbuddy])').click()
        send.click()
        expect(p.locator('[data-recopy]')).to_be_visible()
        expect(p.locator('#status .workFolder')).to_contain_text('C:/测试 & 示例/JygwDrafts/AF124389')
        instruction=p.locator('#status .desktopJob textarea')
        assert '写稿任务' in instruction.input_value() and '/request.md' in instruction.input_value()
        expect(instruction).to_be_hidden()
        p.locator('#status .jobInstruction summary').click()
        instruction.click()
        assert instruction.evaluate('t=>t.readOnly && t.selectionStart===0 && t.selectionEnd===t.value.length')
        assert paper.inner_html()==before
        expect(publish).to_be_disabled()
        notes.fill('再次改动')
        p.evaluate('window.revision=1')
        expect(paper).to_contain_text('修订稿1')
        expect(instruction).to_have_count(0)
        expect(p.locator('.sources')).to_have_count(0)
        expect(publish).to_be_disabled()
        notes.fill('活动初稿')
        expect(publish).to_be_enabled()
        p.evaluate('window.revision=2')
        expect(paper).to_contain_text('修订稿2')
        assert 'discard' not in p.evaluate('window.actions')
        publish.click()
        expect(publish).to_have_text('重新核对原稿')
        notes.fill('保存后继续改')
        expect(publish).to_be_enabled()
        expect(paper).to_contain_text('修订稿2')
        expect(send).to_be_disabled()
        p.evaluate('window.revision=0')
        p.locator('#nav [data-go="yl1"]').click()
        notes.fill('第一次写稿')
        send.click()
        expect(send).to_have_text('取消等待')
        send.click()
        expect(send).to_have_text('生成')
        expect(notes).to_have_value('第一次写稿')
        expect(p.locator('#status')).to_contain_text('已取消等待')
        assert 'discard' in p.evaluate('window.actions')
        p.click('#addFolder')
        p.fill('#exampleText','学术活动预告')
        p.click('#makeTemplate')
        expect(p.locator('#aiStatus')).to_contain_text('自动复制失败')
        field=p.locator('#aiStatus textarea')
        phrase=field.input_value()
        assert '模板任务' in phrase and 'AF124389/request.md' in phrase and 'reply.json' in phrase
        p.click('#aiStatus [data-recopy]')
        expect(p.locator('#aiStatus')).to_contain_text('模板指令已复制')
        expect(field).to_have_value(phrase)
        p.click('#makeTemplate')
        expect(p.locator('#aiStatus')).to_contain_text('已取消')
        expect(field).to_have_count(0)
        expect(p.locator('#exampleText')).to_have_value('学术活动预告')
        browser.close()
