from pathlib import Path
import zipfile
with zipfile.ZipFile('payload.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as out:
    with zipfile.ZipFile('python.zip') as py:
        for x in py.namelist():
            if x not in ('pythonw.exe','python.cat'):
                out.writestr(x,py.read(x))
    for root in [Path('deps'),Path('../overdrive')]:
        for f in root.rglob('*'):
            rel=f.relative_to(root)
            if not f.is_file() or any(k in rel.parts for k in ['__pycache__','bin','tests']) or f.suffix=='.pyc':continue
            out.write(f,rel if root.name=='deps' else Path('overdrive')/rel)
    out.write('../launch.py','launch.py')
    out.write('GO-LICENSE','GO-LICENSE.txt')
