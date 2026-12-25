import base64,json
from pathlib import Path
from overdrive.font import FONT
from overdrive.stage import patterns
from overdrive.show import available,profile,NAMES,STYLES,CAPS
from overdrive.scenes import EFFECTS,PAIR,DEMO as TOUR
from overdrive.app import DEMO
from overdrive.art import artwork
profiles=[]
for key,title,artist,duration in [('ac','All Caps','Madvillain',130.59),('os','On Sight','Kanye West',156.49),('mb',"Mama's Boyfriend",'Kanye West',260.15),('fa','Fancy','Iggy Azalea',200.06)]:
    if not available(key):continue
    rows,frames=profile(key)
    mask,inks=artwork(key)
    profiles.append(dict(key=key,inks=inks,mask=base64.b64encode(mask.tobytes()).decode() if mask is not None else None,title=title,artist=artist,duration=duration,rows=rows,
                         data=base64.b64encode((frames*255).round().astype('uint8').tobytes()).decode()))
text=Path('web.html').read_text(encoding='utf-8').replace('__FONT__',json.dumps(FONT)).replace('__COLORS__',json.dumps(patterns)).replace('__PROFILES__',json.dumps(profiles).replace('</','<\\/')+'.map(p=>({...p,data:atob(p.data)}))')
for name,data in dict(CAPS=CAPS,SCENES=NAMES,STYLES=STYLES,EFFECTS=EFFECTS,PAIR=PAIR,TOUR=TOUR,DEMO=DEMO).items():
    text=text.replace('__'+name+'__',json.dumps(data))
Path('../release').mkdir(exist_ok=True)
Path('../release/Overdrive.html').write_text(text,encoding='utf-8')
