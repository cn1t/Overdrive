from functools import lru_cache
from pathlib import Path
import re
import numpy as np
from .audio import Features

NAMES = ['Helix','Tide','Split','Corona','Prism','Horizon','Rain','Orbit','Bloom','Tunnel','Dunes']
STYLES = ['Rupture','Mist','Amber','Jade','Candy','Neon']
ROOT = Path(__file__).with_name('profiles')

def available(name):
    """Saved shows contain lyrics and covers, so they are not part of the public repository."""
    return all((ROOT/(name+end)).exists() for end in ('.txt','.npz'))

def match(key):
    artist,title,_,seconds = key
    artist = artist.lower()
    title = re.split(r' [(\[]| - ',title.lower())[0].replace('’',"'").strip()
    for name,who,song,d in [('ac','madvillain','all caps',130.59),('os','kanye west','on sight',156.49),
                            ('mb','kanye west',"mama's boyfriend",260.15),
                            ('fa','iggy azalea','fancy',200.06)]:
        if who in artist and title==song and abs(seconds-d)<=1 and available(name):
            return name
    return None

@lru_cache(4)
def profile(name):
    rows = []
    for line in (ROOT/(name+'.txt')).read_text(encoding='utf8').splitlines():
        t,s = line.split(' ',1)
        rows.append((float(t),'' if s.startswith('~') else s))
    with np.load(ROOT/(name+'.npz'),allow_pickle=False) as data:
        frames = data['frames'].astype('f')/255
    return sorted(rows),frames

def recorded(name,t):
    f = profile(name)[1]
    row = f[min(max(int(t*24),0),len(f)-1)]
    return Features(row[0],row[1],row[2:],.55)

def base(genre):
    tag = genre.lower()
    for terms,index in [('ambient classical jazz folk acoustic piano',1),
                        ('metal punk hardstyle industrial rock',0),
                        ('rap hip-hop hiphop trap',2),('soul reggae blues r&b',3),
                        ('pop disco funk',4)]:
        if any(s in tag for s in terms.split()):
            return index
    return 5

def direct(name,t,inst,genre,energy,hook,seed):
    if name=='ac':
        for stop,palette,scene in CAPS:
            if t<stop:
                return palette,scene
        return 2,10
    if name=='os':
        return (1,1) if 77.3<=t<90.65 else (0,int(t/(5 if inst else 7))%3)
    if name=='mb':
        if t<8.7 or 31.7<t<63 or 157<t<178:
            return 3,1
        return 2,[3,0,1][int(t/13)%3]
    if name=='fa':
        if 38<t<58.7 or 88<t<109 or 154<t<174:
            return 4,4
        return 5,[2,0,4][int(t/8)%3]
    if energy<.31:
        return (3 if base(genre) in (2,3) else 1),[1,7,10][int(t/10)%3]
    style = base(genre)
    if energy>.8:
        style = 0 if style in (0,2,5) else 4
    if hook:
        return [0,3,2,2,4,4][style],[2,1,3,3,4,0][style]
    scenes = [(9,2,6,0,3),(1,10,7,8,5),(3,6,5,0,9),(10,8,1,7,3),(4,8,5,7,2),(5,0,9,6,4)]
    return style,scenes[style][(int(t/9)+seed)%5]

# Scene boundaries for the supplied edition. The spectrum itself is measured.
CAPS = [(5.32,1,7),(10.8,2,6),(21.79,3,5),(32.14,2,3),(43.92,2,10),
        (45.69,1,1),(54.2,3,6),(65.27,2,0),(73.42,3,9),(76.53,2,3),
        (87.29,3,7),(98.93,2,5),(107.51,2,6),(110.33,1,1),(117.7,3,8),
        (125.9,2,7),(131,2,10)]
