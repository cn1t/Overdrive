"""One frame of the Overdrive terminal show. No I/O or wall clock here."""
import bisect
import math
import unicodedata
from functools import lru_cache
import numpy as np
from .font import FONT
from .scenes import field,accents,EFFECTS,PAIR
from .show import direct, NAMES, STYLES

patterns=['130e28 320f39 77133b dc1945 ff5031 ceff30 fff6dc 32e8ff','11172d 212644 425180 657fc0 9ab6ef bbf3ff fff9e7 f5bdc1','1f101c 401928 783028 b45130 f09545 ffce65 fff1cf 51dacc','0e1a26 153442 245565 32877c 4dc7b6 ffc862 fff5d3 ff7b53','21112c 3e1445 74246a b6359b fc61ba ffbcdf fff5fc 62f3f5','1a0e3c 391669 6427a8 9453d3 c990ff 6afbea fffffa ff6dae']
PALETTES = [[tuple(bytes.fromhex(c)) for c in p.split()] for p in patterns]

def clean(text):
    return ''.join(c for c in text if c.isprintable() and not unicodedata.combining(c))

def size(text):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in text)

def clock(t):
    return '%02d:%02d'%divmod(int(max(0,t)),60)

@lru_cache(4)
def grid(width,height):
    y,x = np.mgrid[:height,:width]
    u = (x-(width-1)/2)*96/width
    v = (y-(height-3)/2)*20/(height-7)
    return u+48,v+12,np.hypot(u,v*2),np.arctan2(v*2,u)

@lru_cache(640)
def glyph(word,width,height):
    sx = min(max(1,round(height/4.5)),max(1,int(width*.92)//(len(word)*6-1)))
    sy = min(max(1,(height-9)//7),max(1,sx))
    pts = []
    for n,ch in enumerate(word):
        for x,b in enumerate(bytes.fromhex(FONT[ch])):
            for y in range(7):
                if b&(1<<y):
                    pts.append((6*n+x,y))
    u,v = np.array(pts).T
    dy,dx = np.mgrid[:sy,:sx]
    return ((u[:,None]*sx+dx.ravel()).ravel()-((len(word)*6-1)*sx-1)/2,
            (v[:,None]*sy+dy.ravel()).ravel()-(sy*7-1)/2)

@lru_cache(512)
def glyph_px(word,sx,sy):
    """Top-left anchored pixels of a word at an integer scale."""
    pts = []
    for n,ch in enumerate(word):
        for x,b in enumerate(bytes.fromhex(FONT[ch])):
            for y in range(7):
                if b&(1<<y):
                    pts.append((6*n+x,y))
    u,v = np.array(pts).T
    dy,dx = np.mgrid[:sy,:sx]
    return (u[:,None]*sx+dx.ravel()).ravel(),(v[:,None]*sy+dy.ravel()).ravel()

def vscale(sx):
    # Terminal cells are about twice as tall as wide.
    return max(1,(sx+1)//2)

def wordbox(word,sx):
    return (len(word)*6-1)*sx,7*vscale(sx)

@lru_cache(512)
def layout(words,W,H,emph=-1):
    """Wrap words into centered rows at the largest scale that fits.
    Returns (scale, [(x,y,sx,sy) per word]) or None."""
    top,bottom = 3,H-7
    avail_w,avail_h = W-4,bottom-top+1
    if avail_h<7:
        return None
    for s in range(8,0,-1):
        scales = [s+1 if i==emph else s for i in range(len(words))]
        gap = max(3,3*s)
        rows,cur,width = [],[],0
        for i,w in enumerate(words):
            ww = wordbox(w,scales[i])[0]
            if ww>avail_w:
                break
            if cur and width+gap+ww>avail_w:
                rows.append((cur,width))
                cur,width = [],0
            width += (gap if cur else 0)+ww
            cur.append(i)
        else:
            rows.append((cur,width))
            heights = [max(wordbox(words[i],scales[i])[1] for i in r) for r,_ in rows]
            rgap = max(1,vscale(s))
            total = sum(heights)+rgap*(len(rows)-1)
            if total>avail_h:
                continue
            spots = [None]*len(words)
            y = top+(avail_h-total)//2
            for k,((r,width),rh) in enumerate(zip(rows,heights)):
                x = (W-width)//2
                if len(rows)>1:
                    # Staggered rows, like hand-set kinetic type.
                    x += ((k%2)*2-1)*min(max(0,(W-width)//2-2),W//12)
                for i in r:
                    ww,wh = wordbox(words[i],scales[i])
                    spots[i] = (x,y+rh-wh,scales[i],vscale(scales[i]))
                    x += ww+gap
                y += rh+rgap
            return s,spots
    return None

def emphasis(words):
    if len(words)<2:
        return -1
    best = max(range(len(words)),key=lambda i:(len(words[i]),i))
    return best if len(words[best])>=4 else -1

@lru_cache(256)
def chunks(words,W,H):
    """Split a line into groups that each fit on screen at a readable size."""
    least = 2 if W>=110 and H>=30 else 1
    groups,cur = [],[]
    for i,w in enumerate(words):
        trial = cur+[i]
        fit = layout(tuple(words[k] for k in trial),W,H)
        if cur and (len(trial)>6 or not fit or fit[0]<least):
            groups.append(cur)
            cur = [i]
        else:
            cur = trial
    groups.append(cur)
    # Prefer even groups (4+3 rather than 5+2) when they still fit.
    n = len(groups)
    if n>1:
        size,extra = divmod(len(words),n)
        even,k = [],0
        for g in range(n):
            m = size+(g<extra)
            even.append(list(range(k,k+m)))
            k += m
        if all((lambda f:f and f[0]>=least)(layout(tuple(words[i] for i in g),W,H)) for g in even):
            groups = even
    return tuple(tuple(g) for g in groups)

def phrase(line,starts,j,now,W,H):
    """Words of the current chunk revealed so far: [(word,x,y,sx,sy,age,current)]."""
    tokens = line.split()
    letters = [''.join(c for c in unicodedata.normalize('NFKD',w.upper()) if c in FONT) for w in tokens]
    keep = [k for k,w in enumerate(letters) if w]
    if not keep or keep[0]>j:
        return []
    words = tuple(letters[k] for k in keep)
    pos = max(q for q,k in enumerate(keep) if k<=j)
    group = next(g for g in chunks(words,W,H) if pos in g)
    sub = tuple(words[q] for q in group)
    fit = layout(sub,W,H,emphasis(sub)) or layout(sub,W,H)
    if not fit:
        return None
    out = []
    for n,q in enumerate(group):
        if q>pos:
            break
        x,y,sx,sy = fit[1][n]
        out.append((sub[n],x,y,sx,sy,now-starts[keep[q]],q==pos))
    return out

def stamp(canvas,word,x0,y0,sx,sy,age,current,motion,t,floor):
    """Draw one word. Fresh words drop in with an accent flash; older words dim."""
    h,W = canvas.shape
    u,v = glyph_px(word,sx,sy)
    pop = min(1,max(0,age/.18))
    drop = round((1-pop)**2*(2+sy))
    x = x0+u
    y = y0+v-drop
    valid = (x>=0)&(x<W)&(y>=2)&(y<floor)
    x,y = x[valid],y[valid]
    if not len(x):
        return
    if sx>=2:
        canvas[y,np.maximum(0,x-2)] = 47+128*(1 if current else 0)
    for dx,dy in [(0,1),(0,-1),(-1,0),(1,0)]:
        canvas[np.clip(y+dy,2,floor-1),np.clip(x+dx,0,W-1)] = 32
    shade = np.clip(y+1,2,floor-1)
    canvas[shade,np.minimum(W-1,x+1)] = 35+128*(7 if current else 3)
    ink = np.full(len(x),6 if current else 5)
    if pop<1:
        ink[:] = 7
    symbol = np.where((x+y)%3,64,35)
    if current and motion>0:
        shine = np.abs(x-gleam(W,t))<W*.037*motion
        ink[shine] = 6
        symbol[shine] = 64
    canvas[y,x] = symbol+128*ink

def word_starts(at,line,starts,stop):
    if starts:
        return list(starts)
    ts = edges(line)
    return [at+(stop-at)*ts[k] for k in range(len(line.split()))]

@lru_cache(768)
def edges(text):
    weights = [max(2,len(w.strip(',.!?')))**.55 for w in text.split()]
    return np.r_[0,np.cumsum(weights)/sum(weights)]

def lyric_window(rows,i,end):
    at,line = rows[i] if i>=0 else (0,'')
    stop = rows[i+1][0] if i+1<len(rows) else end or at+8
    starts = getattr(line,'starts',())
    count=len(line.split())
    if not starts:
        stop=min(stop,at+max(6,count*.9))
    elif len(starts)>count:
        stop=min(stop,starts[count])
    start=max(at,starts[0]) if starts else at
    return at,line,starts,start,stop

def long_break(rows,t,end,offset=0):
    if not rows:return True
    i=bisect.bisect_right(rows,t,key=lambda v:v[0])-1
    left,right=offset,end+offset if end else math.inf
    for j in range(i,-1,-1):
        _,line,_,start,stop=lyric_window(rows,j,end)
        if line.strip() and start<stop<=t:
            left=max(left,stop)
            break
    for j in range(max(0,i),len(rows)):
        _,line,_,start,stop=lyric_window(rows,j,end)
        if line.strip() and t<start<stop:
            right=min(right,start)
            break
    return right-left>=3

HOLD = 1.5

def hold(rows,t,end):
    """In a gap shorter than HOLD between two lines, the last moment of the finished line,
    so it stays up complete until the next one starts. Otherwise t unchanged."""
    i = bisect.bisect_right(rows,t,key=lambda v:v[0])-1
    held = None
    for j in range(i,-1,-1):
        _,line,_,start,stop = lyric_window(rows,j,end)
        if line.strip() and start<stop:
            if start<=t<stop:
                return t
            if stop<=t:
                held = max(start,stop-1e-4)
                break
    if held is None or t-held>=HOLD:
        return t
    for j in range(i,len(rows)):
        _,line,_,start,stop = lyric_window(rows,j,end)
        if line.strip() and t<start<stop:
            return held if start-held<HOLD else t
    return t

def cue(rows,t,end,title=''):
    t = hold(rows,t,end)
    i = bisect.bisect_right(rows,t,key=lambda v:v[0])-1
    at,line,starts,start,stop=lyric_window(rows,i,end)
    if not line.strip() or t>=stop or t<start:
        return '',0,'',0,0,True
    span = max(.001,stop-at)
    loc = (t-at)/span
    words = line.split()
    if starts:
        j = min(len(words)-1,bisect.bisect_right(starts,t)-1)
        finish = starts[j+1] if j+1<len(starts) else stop
        sec = max(.001,finish-starts[j])
        phase = (t-starts[j])/sec
    else:
        ts = edges(line)
        j = max(0,min(len(words)-1,bisect.bisect_right(ts,loc)-1))
        phase = (loc-ts[j])/(ts[j+1]-ts[j])
        sec = span*(ts[j+1]-ts[j])
    return line,j,words[j],min(1,max(0,phase)),sec,False

def spiral(width,height,t,bass,hit):
    """Three rotating arms, clipped to the music area. One glyph per cell."""
    count = max(24,min(72,width//3))
    radius = 1+.08*bass+.04*hit
    for arm in range(3):
        for i in range(count):
            u = (i+.5)/count
            angle = arm*2*math.pi/3 + 6.6*u + t*.58
            r = (.024+.455*u)*radius
            x = math.floor(width*(.5+r*math.cos(angle)))
            y = math.floor((height-3)/2+(height-7)*r*math.sin(angle))
            if 0<=x<width and 2<=y<height-5:
                spark = (i+arm*4-int(t*8))%13
                code = 42+128*7 if spark==0 else 43+128*4 if i%3==0 else 46+128*3
                yield x,y,code

def trace(canvas,t,bass,hit,bands,style=0):
    """A continuous spectrum trace with a low kick and sharper treble transients."""
    h,w=canvas.shape
    if style==2:return
    if style==1:
        for x,y,code in spiral(w,h,t,bass,hit):canvas[y,x]=code
        return
    mid=(h-3)//2
    prev=None
    for x in range(w):
        u=(x+.5)/w*2-1
        d=abs(u)
        j=min(47,int(d*48))
        power=float(bands[j])
        phase=d*16-t*6
        kick=bass*math.exp(-3.8*(d-.32)**2)*math.sin(phase)
        top=hit*math.sin(phase*3.1+t*5)*(.18+.82*d)
        shift=(.24*kick+.118*top+.18*power*math.sin(phase*1.7+u*3))*(1-.46*d)
        y=max(2,min(h-6,mid+math.floor(.5+(h-7)*shift)))
        if prev is None:prev=y
        slope=y-prev
        for yy in range(min(y,prev)+1,max(y,prev)):
            canvas[yy,x]=124+128*3
        ch=47 if slope<0 else 92 if slope>0 else 61 if abs(y-mid)>1 else 45
        canvas[y,x]=ch+128*(7 if abs(y-mid)>1 or hit>.52 else 4 if power>.25 or slope else 3)
        prev=y

def gleam(width,t):
    # A continuous sweep avoids restarting the effect on rapid word changes.
    return ((t*.46)%1*1.32-.16)*width

def canvas_for(W,H,t,bass,hit,bands,p,mode,word,motion,effect=0,layers=None,inst=False,words=None):
    X,Y,R,A = grid(W,H)
    calm = p in (1,3)
    v = t*(.54 if calm else 1)
    if mode>=5:
        canvas=field(mode,X-48,(Y-12)*2,R,A,v,bass,hit,bands)
    else:
        if mode==0 and (not layers or layers.trace!=1):z=.55*np.cos(abs(Y-12)*2.1-.27*v)+.26*np.cos(X*.37+v)+.15*bass
        elif mode==0:z=np.cos(4*A-R*.41+v*3+math.sin(v)*np.sin(A*6)+bass*.5)
        if mode==1:z=np.cos(Y*.54+np.sin(X*.115+v)*2.8+np.cos(X*.07-v)*2+v+hit*.3)
        if mode==2:z=np.cos(np.abs(X-48)*.31+np.sin(.43*Y+v*3)*2+v*4+bass*1.6)
        if mode==3:z=np.cos(A*17+2*v+np.sin(R*.13-v*2)*2)*.7+np.cos(R*.52-4*v)*.4
        if mode==4:z=np.cos(abs(X-48)*.32+abs(Y-12)*.77-v*4+bass)
        k=np.clip(((z-.24)*5).astype(int),0,4)
        canvas=np.array([32,174,314,427,547])[k]
        if word:canvas[(k==4)&(R<36)]=314
    accents(canvas,t,bass,hit,effect or PAIR[mode],R)
    if word:
        mask=(R<34)&(canvas>=512)
        canvas[mask]=(canvas[mask]%128)+256
    if not word and p==0 and hit>.58:
        for m in range(2):
            yy = 3+int(t*23+m*7)%(H-9)
            canvas[yy] = np.roll(canvas[yy],round(10*hit)*(-1)**m)
    cols = np.arange(0,W,2)
    heights = (bands[np.arange(len(cols))*48//len(cols)]*(H-7)*(.18 if mode>=5 else .35)).astype(int)
    floor = H-5
    canvas[:floor,::2] = np.where(np.arange(floor)[:,None]>=floor-heights,380,canvas[:floor,::2])
    valid = heights>0
    canvas[floor-heights[valid],cols[valid]] = 573
    center = (H-4)/2
    trace(canvas,t,bass,hit,bands,layers.trace if layers else 0)
    if layers is not None:
        level=float(np.mean(bands))
        dt=layers.time-layers.prev if layers.key is not None else -1
        layers.level=level if dt<0 or dt>.5 else layers.level+(1-math.exp(-dt*1.5))*(level-layers.level)
        layers.apply(canvas,mode,p,bass,inst)
    if words:
        for item in words:
            stamp(canvas,*item,motion,t,floor)
    elif word:
        u,w = glyph(word,W,H)
        # Keep each glyph intact. Fast words lock to the grid.
        zoom = 1+motion*.012*bass
        wave = .55*motion*np.sin(u*.09+t*3) if p in (1,3,4) else 0
        x = np.floor(W/2+u*zoom-.35*w).astype(int)
        y = np.floor(center+.5+w+wave).astype(int)
        valid = (x>=0)&(x<W)&(y>=2)&(y<floor)
        x,y,w = x[valid],y[valid],w[valid]
        for off in [6,3]:
            canvas[y,np.maximum(0,x-off)] = 47+128*(1 if off==6 else 3)
        for dx,dy in [(0,1),(0,-1),(-1,0),(1,0)]:
            canvas[y+dy,np.clip(x+dx,0,W-1)] = 32
        canvas[y+1,np.minimum(W-1,x+1)] = 35+128*7
        ink = np.where(w<1,6,5)
        symbol = np.where((x+y)%3,64,35)
        if motion>0:
            shine = np.abs(x+.65*w-gleam(W,t))<W*.037*motion
            ink[shine] = 6
            symbol[shine] = 64
            edge = shine & (canvas[y+1,np.minimum(W-1,x+1)]==35+128*7)
            canvas[y[edge]+1,np.minimum(W-1,x[edge]+1)] = 35+128*6
        canvas[y,x] = symbol+128*ink
    canvas[:2] = 32
    canvas[floor:] = 32
    return canvas

def frame(W,H,t,duration,artist,title,rows,features,status,genre='',scene=-1,
          offset=0,profile=None,style=-1,repeats=(),seed=0,intensity=1,speed=1,big=True,effect=0,layers=None,vclock=None):
    """big: 0/False off, 1/True phrase (several words pop in), 2 single word."""
    line,j,hero,phase,sec,inst = cue(rows,t+offset,duration,title)
    if not big:
        hero = ""
    p,mode = direct(profile,t,inst,genre,features.energy,line.casefold() in repeats,seed)
    if not profile and features.mood:
        if features.section=='BREAK' or features.mood in ('serene','melancholy'):
            p,mode = 1,[1,7,10][int(t/9)%3]
        elif features.section=='SURGE' or features.mood in ('fierce','euphoric'):
            p,mode = (4,[4,8][int(t/8)%2]) if p==4 else (0,[2,9,6][int(t/8)%3])
        elif features.mood=='brooding':
            mode = [3,6,5][int(t/9)%3]
        elif features.mood=='bright':
            mode = [4,8,7][int(t/9)%3]
    if style>=0:
        p = style
    if scene>=0:
        mode = scene
    word = ''.join(c for c in unicodedata.normalize('NFKD',hero.upper()) if c in FONT)
    if len(word)*6>W and big!=1:
        word = ''
    motion = min(1,max(0,(sec-.38)/.35))*min(1,intensity)
    placed = None
    if word and big==1:
        i = bisect.bisect_right(rows,hold(rows,t+offset,duration),key=lambda r:r[0])-1
        at,_,starts,_,stop = lyric_window(rows,i,duration)
        placed = phrase(line,word_starts(at,line,starts,stop),j,t+offset,W,H)
        if placed is None and len(word)*6>W:
            word = ''
    if layers is not None: layers.time=t
    canvas = canvas_for(W,H,t*speed if vclock is None else vclock,max(features.bass,features.beat)*intensity,features.hit*intensity,features.bands,p,mode,word,motion,effect=effect,layers=layers,inst=inst and long_break(rows,t+offset,duration,offset),words=placed)
    chars = [[chr(c&127) for c in row] for row in canvas.tolist()]
    colors = (canvas>>7).tolist()
    def label(y,x,s,c,limit=None):
        x = max(0,x)
        stop = min(W,x+(limit or W))
        for ch in clean(s):
            count = 2 if unicodedata.east_asian_width(ch) in 'WF' else 1
            if x+count>stop:
                break
            chars[y][x] = ch
            colors[y][x] = c
            if count==2:
                chars[y][x+1] = ''
            x+=count
    label(0,1,'OVERDRIVE',4)
    head = clean((artist+' / '+title).upper())
    label(0,max(12,(W-size(head))//2),head,6,W-13)
    if not word and hero:
        label(H//2,(W-size(hero))//2,hero,6)
    if not inst:
        words = [clean(w.upper()) for w in line.split()]
        # Keep the active token in view even on narrow terminals.
        left,right = j,j+1
        used = size(words[j])
        while left>0 or right<len(words):
            before = left>0 and (right==len(words) or j-left<right-j)
            add = size(words[left-1 if before else right])+1
            if used+add>W-2:
                break
            used+=add
            left-=int(before)
            right+=int(not before)
        x = max(0,(W-used)//2)
        for i in range(left,right):
            s = words[i]
            label(H-4,x,s,6 if i==j else 5 if i<j else 4)
            if i==j:
                label(H-3,x,'='*size(s),7)
            x+=size(s)+1
    elif rows or 'INSTRUMENTAL' in status:
        label(H-4,(W-12)//2,'INSTRUMENTAL',4)
    label(H-2,1,clock(t),5)
    label(H-2,W-6,clock(duration),5)
    cut = max(0,min(W-16,round(t/(duration or 1)*(W-16)))) if duration else 0
    label(H-2,8,'='*cut,4)
    label(H-2,8+cut,'.'*(W-16-cut),2)
    if effect:
        status = EFFECTS[effect]+' / '+status
    label(H-1,1,status,4,W-25)
    scheme='Cover' if layers and layers.influence and layers.inks else STYLES[p]
    right = f'{scheme} {NAMES[mode]} {offset:+.1f}s'
    label(H-1,W-len(right)-1,right,5)
    return chars,colors,layers.palette(PALETTES[p]) if layers is not None else PALETTES[p]

@lru_cache(16)
def escapes(palette):
    return ['\033[38;2;%d;%d;%dm'%c for c in palette]

def ansi(data):
    chars,colors,palette = data
    codes = escapes(tuple(palette))
    out = ['\033[H\033[48;2;6;6;6m']
    last = -1
    for i,(line,inks) in enumerate(zip(chars,colors)):
        if i:
            out.append('\r\n')
        for c,k in zip(line,inks):
            if k!=last and c and c!=' ':
                out.append(codes[k])
                last=k
            out.append(c)
    return ''.join(out)
