"""Offline coverage for the WeChat file-drop path, including a real HEVC decode."""
import base64
from io import BytesIO
from pathlib import Path
import sys

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'studio'), str(ROOT)]
import author
import shared_text
import template_ai
from render import render


# Synthetic red 32x32 frame, encoded with libx265 (info=0). WXGF's displayed
# size is odd, so decoding the padded frame without cropping would fail.
FRAME = base64.b64decode(
    'AAAAAUABDAH//wFgAAADAJAAAAMAAAMAHpWYCQAAAAFCAQEBYAAAAwCQAAADAAADAB6gQghZ'
    'ZWa5MrwFoCAAAAMAIAAAAwMhAAAAAUQBwXPQiQAAASgBrx2A8A4I/+OYP5S8Lmu8')
HEADER = bytes.fromhex('77786766 13 0002 001f 001f 00000000004001a2 03020200010602020050')
WXGF = (HEADER + (len(FRAME)+9).to_bytes(4, 'big') + len(FRAME).to_bytes(4, 'big') +
        FRAME + bytes.fromhex('75f0d33c') + bytes(20))


def picture(data, name='640.wxpic'):
    return dict(name=name, data=base64.b64encode(data).decode('ascii'))


def raster(fmt, color='blue'):
    raw = BytesIO()
    Image.new('RGB', (16, 11), color).save(raw, fmt)
    return raw.getvalue()


def test_wechat_photo_for_draft_and_template(tmp_path):
    original = picture(WXGF)
    preview = author.wechat_image(original)
    assert preview['type'] == 'image/png'
    with Image.open(BytesIO(base64.b64decode(preview['data']))) as im:
        assert im.size == (31, 31) and im.getpixel((5, 5))[0] > 235
    normalized = dict(name='640.wxpic', data=preview['data'])
    _, photos = author.collect({'files': [original, normalized]}, tmp_path)
    assert list(photos) == ['P1']
    assert Path(photos['P1']['path']).read_bytes() == base64.b64decode(preview['data'])
    _, sheets = template_ai.source({'files': [normalized]}, tmp_path, lambda *_: None)
    with Image.open(sheets[0]) as im:
        assert im.size == (31, 31)


@pytest.mark.parametrize('fmt', ['JPEG', 'PNG', 'WEBP', 'GIF', 'BMP'])
def test_wechat_picture_detection_by_content(fmt):
    raw = raster(fmt)
    preview = author.wechat_image(picture(raw, '640.WXPIC'))
    with Image.open(BytesIO(base64.b64decode(preview['data']))) as im:
        assert im.size == (16, 11)
        assert im.get_format_mimetype() == preview['type']
        assert im.format in {'JPEG', 'PNG', 'GIF'}


@pytest.mark.parametrize('bad', [b'wxgf', HEADER, WXGF[:-36], b'<html>not an image</html>',
                                 WXGF[:7] + b'\xff'*4 + WXGF[11:], WXGF + FRAME])
def test_bad_wechat_picture_rejected_before_generation(bad):
    with pytest.raises(author.Problem, match=r'640\.wxpic 无法导入'):
        author.wechat_image(picture(bad))


def test_wechat_drop_into_both_panels(tmp_path):
    html = tmp_path / 'index.html'
    html.write_text(render(shared_text.decode((ROOT / shared_text.FILE).read_bytes())), encoding='utf8')
    with sync_playwright() as pw:
        channel = 'msedge' if sys.platform == 'win32' else None
        if not channel and not Path(pw.chromium.executable_path).exists():
            pytest.skip('Requires Chromium or Edge for the WebView2 UI test')
        browser = pw.chromium.launch(channel=channel, headless=True)
        page = browser.new_page(viewport={'width': 1400, 'height': 950})
        page.route('https://**/*', lambda route: route.abort())
        page.expose_function('decodePicture', author.wechat_image)
        page.add_init_script("""
          let recv, frames='';
          window.chrome.webview={
            addEventListener(_, fn){recv=fn},
            async postMessage(packet){
              if(!['!', '+'].includes(packet[0]))return;
              frames+=packet.slice(1);
              if(packet[0]==='+')return;
              const {id,action,body}=JSON.parse(frames);
              frames='';
              const reply={id,done:true,data:{}};
              if(action==='tools')reply.data={codex:true};
              if(action==='wechatImage'){
                try{reply.data=await window.decodePicture(body)}
                catch(e){reply.failure=e.message}
                if(window.hold)await new Promise(resolve=>{
                  window.finishRead=resolve;
                  document.body.dataset.reading='true';
                });
              }
              queueMicrotask(()=>recv({data:'!'+JSON.stringify(reply)}));
            }
          };
          window.dropPictures=([target,images])=>{
            const dataTransfer=new DataTransfer();
            for(const data of images){
              const bytes=Uint8Array.from(atob(data),ch=>ch.charCodeAt(0));
              dataTransfer.items.add(new File([bytes],'640.wxpic',{type:'image/wxpic',lastModified:1}));
            }
            document.querySelector(target).dispatchEvent(new DragEvent('drop',{dataTransfer,bubbles:true}));
          };
        """)
        page.goto(html.as_uri())
        red = picture(WXGF)['data']
        a, b = [picture(raster('BMP', color))['data'] for color in ('blue', 'green')]
        assert len(a) == len(b)
        page.evaluate('dropPictures', ['#drop', [a, b, red, a]])
        expect(page.locator('#message')).to_contain_text('已添加过')
        expect(page.locator('#fileList img')).to_have_count(3)
        for i, width in enumerate((16, 16, 31)):
            expect(page.locator('#fileList img').nth(i)).to_have_js_property('naturalWidth', width)
        page.click('#clear')
        page.evaluate('window.hold=true')
        page.evaluate('dropPictures', ['#drop', [red]])
        expect(page.locator('body')).to_have_attribute('data-reading', 'true')
        expect(page.locator('#send')).to_be_disabled()
        page.click('[data-remove-file]')
        page.evaluate('window.hold=false;window.finishRead()')
        page.evaluate('dropPictures', ['#drop', [picture(b'wxgf')['data']]])
        expect(page.locator('#message')).to_contain_text('无法导入')
        expect(page.locator('#fileList .fileline')).to_have_count(0)
        expect(page.locator('#send')).to_be_enabled()
        page.click('#addFolder')
        page.evaluate('dropPictures', ['#exampleDrop', [red]])
        expect(page.locator('#exampleList img')).to_have_js_property('naturalWidth', 31)
        expect(page.locator('#makeTemplate')).to_be_enabled()
        page.click('#exampleList button')
        expect(page.locator('#exampleList button')).to_have_count(0)
        browser.close()
