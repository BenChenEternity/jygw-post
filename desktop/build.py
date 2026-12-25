"""Build the shared frontend, the Windows WebView2 host and the single-file desktop application."""
import argparse
import importlib.metadata as metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0]=[str(ROOT/'studio'),str(ROOT)]
from render import render
from shared_text import FILE,decode

NAME='力工推文工作台'


def make_icon(path):
    # Match the three white layers and the dark red tile in the shared page header.
    from PIL import Image, ImageDraw
    icon=Image.new('RGBA',(512,512))
    pen=ImageDraw.Draw(icon)
    pen.rounded_rectangle((0,0,511,511),radius=141,fill='#90202b')
    for points in [[(3,17),(12,21),(21,17)],[(3,12),(12,16),(21,12)],
                   [(3,7),(12,11),(21,7),(12,3),(3,7)]]:
        pts=[(64+x*16,64+y*16) for x,y in points]
        pen.line(pts,fill='white',width=28,joint='curve')
        for x,y in pts:pen.ellipse((x-13,y-13,x+13,y+13),fill='white')
    icon.save(path,sizes=[(n,n) for n in (16,20,24,32,48,64,128,256)])


def build(work,dist,host_only=False):
    host=work/'host'
    ui=host/'ui'
    ui.mkdir(parents=True,exist_ok=True)
    html=render(decode((ROOT/FILE).read_bytes()))
    (ui/'index.html').write_text(html,encoding='utf-8',newline='\n')
    icon=work/'studio.ico'
    make_icon(icon)
    lib=Path(metadata.distribution('pywebview').locate_file('webview/lib'))
    for source in ('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll',
                   'runtimes/win-x64/native/WebView2Loader.dll'):
        shutil.copy2(lib/source,host/Path(source).name)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(csc),'/nologo','/optimize+','/platform:x64','/target:exe','/codepage:65001',
                    '/win32manifest:'+str(HERE/'app.manifest'),'/win32icon:'+str(icon),
                    '/out:JygwWindow.exe','/r:System.Windows.Forms.dll','/r:System.Drawing.dll',
                    '/r:Microsoft.Web.WebView2.Core.dll','/r:Microsoft.Web.WebView2.WinForms.dll',
                    str(HERE/'WorkBuddy.cs'), str(HERE/'Window.cs')],cwd=host,check=True)
    if host_only:return
    license_dir=work/'notices'
    license_dir.mkdir(exist_ok=True)
    for name in ['python-docx','lxml','Pillow','beautifulsoup4','soupsieve','typing_extensions',
                 'pypdf','playwright','greenlet','pywebview','imageio-ffmpeg']:
        d=metadata.distribution(name)
        for item in d.files or []:
            if '.dist-info/' in item.as_posix() and any(part in item.name.upper() for part in ('LICENSE','COPYING','NOTICE')):
                shutil.copyfile(d.locate_file(item),license_dir/(name+'-'+item.name))
    from imageio_ffmpeg import get_ffmpeg_exe
    (license_dir/'FFmpeg.txt').write_bytes(subprocess.check_output(
        [get_ffmpeg_exe(),'-hide_banner','-L'],stderr=subprocess.STDOUT))
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--windowed','--onefile',
        '--noupx','--name',NAME,'--icon',str(icon),'--paths',str(ROOT/'studio'),'--paths',str(ROOT),
        '--workpath',str(work/'freeze'),'--specpath',str(work),'--distpath',str(dist),
        '--add-data',str(host)+';host','--add-data',str(license_dir)+';notices',
        '--add-data',str(ROOT/'studio/*.json')+';.','--add-data',str(ROOT/'config')+';config',
        '--collect-data','playwright','--exclude-module','webview','--exclude-module','pytest',
        '--exclude-module','tkinter',
        str(HERE/'main.py')],cwd=ROOT,check=True)
    print(dist/(NAME+'.exe'))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--work',type=Path,default=ROOT/'build'/'desktop')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--host-only',action='store_true')
    args=p.parse_args()
    build(args.work.resolve(),args.dist.resolve(),args.host_only)
