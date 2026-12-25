"""Validate and transfer only the exact unit image selected in the AI reply."""
from http.client import HTTPException
from io import BytesIO
from ipaddress import ip_address, ip_network
import re
import socket
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from PIL import Image

from profiles import page_id
from ai_contract import Problem
import generation
from xiumi_writer.document import prepare_image


def enabled(key, fields):
    return key == 'qc1' and 'b3' in fields


LOOKUP = """单位配图由你选定。unitName 写参访单位全称，使用该单位的标志或标准字（logo），或由该单位正式发布、完整标有单位名称的代表性建筑、门牌（sign）。不能使用其他单位的标志。
只可按公开单位名检索，打开来源页并目视核实原图。有可靠配图时 marks 只写一项，kind 为 logo 或 sign，marking 逐字写出图中的单位全称。若用本期附件，file 填 P 编号，page 留空，sections.b3 中唯一一条 entry 的 image 填同一 P 编号。若用公开原图，page 填实际来源页，file 填该网页同一域名下可直接读取的完整 HTTPS 原图网址，sections.b3 中唯一一条 entry 的 image 填 B1。禁止猜测网址，禁止只给官网首页。其他模块不能重复使用此图。不能核实原图时，marks 和 sections.b3 同时返回空数组，继续交付其他模块。
"""

PROXY_RANGES = (ip_network('198.18.0.0/15'),ip_network('2001:2::/48'))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(url, limit):
    """No browser credentials, redirects, local destinations or active content."""
    generation.check()
    ident = page_id(url)
    if not ident or ident[0] != 'https' or urlsplit(url).port not in (443,None):
        raise ValueError('需使用公开 HTTPS 原址')
    host = urlsplit(url).hostname
    if host.endswith(('.local','.localhost','.internal','.lan')):
        raise ValueError('非公开域名')
    for *_, addr in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM):
        ip = ip_address(addr[0])
        # Some desktop network proxies resolve public names into benchmark ranges.
        if ip.is_multicast or (not ip.is_global and not any(ip in net for net in PROXY_RANGES)):
            raise ValueError('非公开地址')
    request = Request(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) JygwStudio/1.0'})
    with build_opener(NoRedirect).open(request,timeout=5) as response:
        if response.headers.get_content_type() not in ('image/png','image/jpeg','image/webp'):
            raise ValueError('原图链接未返回可用图片')
        data = response.read(limit+1)
        generation.check()
        if len(data)>limit or response.status!=200:
            raise ValueError('资源过大或无法访问')
        return data


def compact(value):
    return re.sub(r'[\s*]', '', value).replace('（','(').replace('）',')')


def validate_bytes(raw):
    with Image.open(BytesIO(raw)) as im:
        if (im.format not in {'PNG','JPEG','WEBP'} or im.width*im.height>24000000
                or im.width<220 or im.height<44 or getattr(im,'is_animated',False)):
            raise ValueError('非合格静态配图')
        im.verify()
    with Image.open(BytesIO(raw)) as im:
        im.thumbnail((480,480))
        pixels = on_white(im).convert('L').histogram()
        if sum(pixels[:205])<im.width*im.height*.01:
            raise ValueError('在推文白底上不可辨认')


def on_white(im):
    if 'A' not in im.getbands() and 'transparency' not in im.info:
        return im.convert('RGB')
    canvas = Image.new('RGB',im.size,'white')
    rgba = im.convert('RGBA')
    canvas.paste(rgba,mask=rgba.getchannel('A'))
    return canvas


class UnitImages:
    """Cache only exact assets for revisions of this draft. No page lookups or substitutions."""
    def __init__(self, root, photos):
        self.root, self.photos = root, photos
        self.cache = {}

    def apply(self, result, material):
        rows = result['sections']['b3']
        marks = result['marks']
        if not marks and not rows:
            return dict(self.photos), None
        if len(marks)!=1 or len(rows)!=1:
            raise Problem('AI 必须明确指定一张单位配图。请补充图片或关闭该模块。')
        mark = marks[0]
        unit = compact(result['unitName'])
        if (not 4<=len(unit)<=90 or compact(mark['marking'])!=unit or
                (unit not in compact(material) and not self.photos) or
                any(compact(s['unit'])!=unit for s in result.get('sources',[]))):
            raise Problem('AI 指定的配图标识与参访单位不一致，已停止。')
        ref = rows[0]['image']
        url = mark['file']
        photos = dict(self.photos)
        source = None
        if not mark['page']:
            if ref != url or ref not in photos or '二维码' in photos[ref]['label']:
                raise Problem('单位配图必须与 AI 选定的本期图片编号一致。')
            photo = photos[ref]
        else:
            if (ref!='B1' or not page_id(mark['page']) or not page_id(url) or
                    urlsplit(url).scheme!='https' or urlsplit(url).hostname!=urlsplit(mark['page']).hostname):
                raise Problem('单位配图需要来源页和同域名的 HTTPS 原图直链，已停止。')
            if url not in self.cache:
                try:
                    raw=download(url,8*1024*1024)
                    validate_bytes(raw)
                    self.cache[url]=prepare_image(raw,self.root/'images',name='unit'+str(len(self.cache)))
                except (HTTPException,OSError,ValueError,Image.DecompressionBombError,SyntaxError,LookupError):
                    raise Problem('AI 指定的单位原图无法读取或格式无效，已停止。') from None
            photo=self.cache[url]
            source=dict(title='单位配图',url=mark['page'],unit=unit,fact=mark['marking'])
        photos[ref]=dict(photo,unit_mark=mark['kind'])
        return photos,source


def research_assets(result, photos, root, cache):
    """Resolve named files, never a webpage. Keep source attribution outside the article."""
    sources=[]
    for item in result.get('references',[]):
        if not page_id(item['url']) or not item['title'].strip() or not item['fact'].strip():
            raise Problem('补充资料缺少来源，请在原会话中确认。')
        sources.append(dict(item))
    rows = result.get('webImages',[])
    refs = {e['image'] for entries in result['sections'].values() for e in entries if e['image'].startswith('W')}
    if len(refs)!=len(rows) or refs!={r['ref'] for r in rows} or len({r['file'] for r in rows})!=len(rows):
        raise Problem('配图与图源未对应，请在原会话中确认。')
    assigned=dict(photos)
    for row in rows:
        label=row['description'].strip()
        url=row['file']
        if (not label or not page_id(row['page']) or not page_id(url) or
                urlsplit(url).scheme!='https' or url==row['page']):
            raise Problem('网络配图缺少有效来源，请在原会话中确认。')
        if url not in cache:
            try:
                raw=download(url,8*1024*1024)
                validate_bytes(raw)
                cache[url]=prepare_image(raw,root/'images',name='web'+str(len(cache)))
            except (HTTPException,OSError,ValueError,Image.DecompressionBombError,SyntaxError,LookupError):
                raise Problem('选定的配图无法显示，请在原会话中更换。') from None
        assigned[row['ref']]=dict(cache[url],label=label)
        sources.append(dict(title='配图 · '+label,url=row['page'],fact='发布前请核实使用权限。'))
    return assigned,sources
