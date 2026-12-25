"""Build ../../Overdrive.exe in one step: python windows/make_exe.py [output] (from Source or anywhere).

Downloads the Windows embeddable CPython once, installs win_amd64 wheels into deps/,
packs payload.zip (build.py) and compiles the Go launcher that embeds it.
"""
import os, shutil, subprocess, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = '3.12.10'
DEPS = ['numpy>=1.24','Pillow>=11','certifi','PyAudioWPatch','winrt-Windows.Storage.Streams','winrt-Windows.Media.Control',
        'winrt-Windows.Foundation','winrt-Windows.Foundation.Collections','winrt-Windows.Media']

def main():
    out = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else (HERE/'../../Overdrive.exe').resolve()
    os.chdir(HERE)
    if not Path('python.zip').exists():
        url = f'https://www.python.org/ftp/python/{PY}/python-{PY}-embed-amd64.zip'
        print('Downloading', url)
        urllib.request.urlretrieve(url, 'python.zip.part')
        os.replace('python.zip.part', 'python.zip')
    if not Path('deps').exists():
        print('Installing dependencies')
        subprocess.check_call([sys.executable,'-m','pip','install','--quiet','--only-binary=:all:','--platform','win_amd64',
                               '--python-version','3.12','--implementation','cp','--target','deps.part',*DEPS])
        os.replace('deps.part','deps')
    print('Packing payload')
    subprocess.check_call([sys.executable,'build.py'])
    if not Path('go.mod').exists():
        Path('go.mod').write_text('module overdrive\n\ngo 1.21\n')
    print('Compiling', out)
    env = dict(os.environ, GOOS='windows', GOARCH='amd64', CGO_ENABLED='0')
    subprocess.check_call(['go','build','-trimpath','-ldflags=-s -w','-o',str(out),'.'], env=env)
    Path('payload.zip').unlink()
    print('Done:', out, f'{out.stat().st_size/1e6:.1f} MB')

if __name__ == '__main__':
    main()
