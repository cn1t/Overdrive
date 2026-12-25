"""Build ../../Overdrive-Linux-x86_64 in one step: python linux/make_linux.py [output] (from anywhere).

Works on Windows or Linux with Python 3.12 and Go. Downloads a pinned standalone CPython once,
installs the Linux wheels into deps/, packs payload.tar.gz and compiles the launcher that embeds it.
Needs glibc 2.28 or newer to run.
"""
import hashlib, io, os, subprocess, sys, tarfile, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAG,PY = '20261215','3.12.16'
SHA = '482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad'
URL = (f'https://github.com/astral-sh/python-build-standalone/releases/download/{TAG}/'
       f'cpython-{PY}%2B{TAG}-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz')
DEPS = ['numpy>=1.24','Pillow>=11','certifi']
SKIP = {'site-packages','test','tests','idlelib','lib2to3','tkinter','turtledemo','ensurepip','__pycache__','pydoc_data'}
START = b"import os,sys\nroot=os.path.dirname(os.path.abspath(__file__))\nsys.path[:0]=[root,root+'/deps']\nimport runpy\nrunpy.run_path(root+'/launch.py',run_name='__main__')\n"

def wanted(name):
    if name in ('python/bin/python3.12','python/lib/libpython3.12.so.1.0','python/lib/libncursesw.so.6'):
        return True
    parts = name.split('/')
    return name.startswith('python/lib/python3.12/') and not SKIP&set(parts) and not parts[3].startswith('config-')

def pack():
    with tarfile.open('payload.tar.gz','w:gz',compresslevel=6) as out:
        def add(name,data,mode=0o600):
            info = tarfile.TarInfo(name)
            info.size,info.mode = len(data),mode
            out.addfile(info,io.BytesIO(data))
        with tarfile.open('python.tar.gz') as py:
            for member in py:
                if (member.isfile() or member.issym()) and wanted(member.name):
                    add(member.name,py.extractfile(member).read(),0o700 if '/bin/' in member.name else 0o600)
        for root,prefix in [(Path('deps'),'deps/'),(Path('../overdrive'),'overdrive/')]:
            for f in sorted(root.rglob('*')):
                rel = f.relative_to(root)
                if f.is_file() and not {'__pycache__','bin','tests'}&set(rel.parts):
                    add(prefix+rel.as_posix(),f.read_bytes())
        add('launch.py',Path('../launch.py').read_bytes())
        add('start.py',START)

def main():
    out = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else (HERE/'../../Overdrive-Linux-x86_64').resolve()
    os.chdir(HERE)
    if not Path('python.tar.gz').exists():
        print('Downloading',URL)
        urllib.request.urlretrieve(URL,'python.tar.gz.part')
        os.replace('python.tar.gz.part','python.tar.gz')
    if hashlib.sha256(Path('python.tar.gz').read_bytes()).hexdigest()!=SHA:
        sys.exit('python.tar.gz does not match the expected checksum; delete it and retry')
    if not Path('deps').exists():
        print('Installing dependencies')
        subprocess.check_call([sys.executable,'-m','pip','install','--quiet','--only-binary=:all:',
                               *sum((['--platform',f'manylinux_2_{v}_x86_64'] for v in (28,27,17)),[]),'--platform','manylinux2014_x86_64',
                               '--python-version','3.12','--implementation','cp','--target','deps.part',*DEPS])
        os.replace('deps.part','deps')
    print('Packing payload')
    pack()
    print('Compiling',out)
    try:
        subprocess.check_call(['go','build','-trimpath','-ldflags=-s -w','-o',str(out),'.'],
                              env=dict(os.environ,GOOS='linux',GOARCH='amd64',CGO_ENABLED='0'))
    finally:
        Path('payload.tar.gz').unlink()
    out.chmod(0o755)
    print('Done:',out,f'{out.stat().st_size/1e6:.1f} MB')

if __name__=='__main__':
    main()
