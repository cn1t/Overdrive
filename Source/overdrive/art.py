"""Small luminance maps and palette interpolation."""
from pathlib import Path
import io, re, subprocess, os
import numpy as np
from functools import lru_cache

def tones(pixels):
    """Vote by hue family. Area and chroma both matter for small vivid details."""
    bins={}
    for pixel in pixels.reshape(-1,3):
        c=list(map(int,pixel))
        low=min(c)
        span=max(c)-low
        if span<34:continue
        key=tuple(((v-low)*4+span//2)//span for v in c)
        bucket=bins.setdefault(key,[0,0,0,0,0])
        weight=span*span
        bucket[0]+=weight
        bucket[1]+=1
        for i,v in enumerate(c):bucket[i+2]+=v*weight
    candidates=[z for z in bins.values() if z[1]>=pixels.size/3*.004]
    if not candidates:return [(180,180,180)]
    z=max(candidates,key=lambda x:x[0])
    return [tuple((v+z[0]//2)//z[0] for v in z[2:])]

def tint(target,inks,p,level):
    if not inks:return target
    c=inks[0]
    span=max(c)-min(c)
    drive=(.76+.24*min(1,level*2))*(.48 if p==1 else .8 if p==3 else 1)
    def accent(value,sat):
        if not span:return (value,)*3
        amount=drive*sat*min(1,span/150)
        return tuple(int(value*(1-amount*(max(c)-b)/span)+.5) for b in c)
    return [(14,)*3,(42,)*3,(78,)*3,(128,)*3,accent(255,.88),
            (202,)*3,(250,)*3,accent(234,.99)]

def analyze(rgb):
    inks=tones(rgb)
    c=np.array(inks[0])
    pixels=rgb.astype(int)
    lum=(pixels @ np.array([299,587,114])+500)//1000
    span=np.ptp(c)
    if span:
        diff=pixels-pixels.min(axis=2,keepdims=True)
        s=diff.max(axis=2)
        err=abs(diff*span-(c-c.min())*s[:,:,None]).max(axis=2)
        lum+=256*((s>=max(32,.42*span))&(err<.37*span*s))
    return lum.astype('<u2'),inks

def spotify_cover(image):
    """Locate the white icon + wordmark below a Windows Spotify cover."""
    from PIL import Image
    w,h=image.size
    if min(w,h)<40 or not .65<=w/h<=1.5:return image
    scale=min(1,480/max(w,h))
    probe=image.resize((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS)
    gray=np.asarray(probe.convert('L'),dtype=int)
    height,width=gray.shape
    bright=gray>=150
    def runs(flags):
        return np.flatnonzero(np.diff(np.r_[False,flags,False])).reshape(-1,2)
    for top,bottom in reversed(runs(bright.any(axis=1))):
        size=bottom-top
        if not (.60*height<=top and .065*height<=size<=.24*height):continue
        logo=bright[top:bottom]
        spans=runs(logo.any(axis=0))
        if len(spans)<2:continue
        left,icon_end=spans[0]
        right=spans[-1,1]
        span=right-left
        center=round((left+right)/2)
        if not (3.15*size<=span<=4.55*size and abs(center-width/2)<.09*width):continue
        if not (.78*size<=icon_end-left<=1.18*size and spans[1,0]-icon_end<.42*size):continue
        if not (.4<logo[:,left:icon_end].mean()<.85 and .12<logo[:,icon_end:right].mean()<.58):continue
        # The logo is about 80% of the cover width. Refine both edges
        # against the surrounding matte, including low-contrast artwork.
        side=round(span/.80)
        end=top-round(.055*side)
        if end<.88*side or side>width*1.14:continue
        band=gray[max(0,end-round(.9*side)):end-round(.1*side)]
        edges=np.abs(np.diff(band,axis=1)).mean(axis=0)
        def boundary(x):
            radius=max(2,round(side*.055))
            lo,hi=max(1,x-radius),min(width-1,x+radius)
            if hi<lo:return x
            best=lo+int(edges[lo-1:hi].argmax())
            return best if edges[best-1]>16 else x
        x0=boundary(center-side//2)
        x1=boundary(center+(side+1)//2)
        side=min(x1-x0,width,end)
        x0=max(0,min(width-side,round((x0+x1-side)/2)))
        if gray[end:top,x0:x0+side].mean()>70:continue
        return image.crop(tuple(round(v/scale) for v in (x0,end-side,x0+side,end)))
    return image

def thumbnail(source,spotify=False):
    from PIL import Image,ImageOps
    with Image.open(source,formats=('PNG','JPEG','WEBP','BMP')) as im:
        if im.width*im.height>20000000:raise ValueError('Cover too large')
        rgb=im.convert('RGB')
        if spotify:
            if 'A' in im.getbands():
                rgb=Image.new('RGB',im.size)
                rgb.paste(im,mask=im.getchannel('A'))
            rgb=spotify_cover(rgb)
        square=ImageOps.fit(rgb,(160,160))
        return np.asarray(square.resize((160,80),Image.Resampling.LANCZOS))

def reduce_image(source):
    return analyze(thumbnail(source))

@lru_cache(4)
def artwork(name):
    if not name:return None,[]
    path=Path(__file__).with_name('profiles')/(name+'-art.npz')
    if not path.exists():return None,[]
    with np.load(path,allow_pickle=False) as data:return analyze(data['rgb'])

def saved():
    return artwork('ac')[0]

COVERS=re.compile(r'https://(?:i\.scdn\.co/image/[a-fA-F0-9]{20,100}|(?:lh3|yt3)\.(?:googleusercontent|ggpht)\.com/[\w=./-]{10,400}|i\.ytimg\.com/[\w=./?&%-]{10,400})')

def fetch(song,args,art_ref,source_app=""):
    try:
        if args.cover:
            song.art,song.inks=reduce_image(args.cover)
            return
        local=art_ref and not isinstance(art_ref,str)
        if local:
            import asyncio
            from winrt.windows.storage.streams import DataReader
            async def read():
                stream=await art_ref.open_read_async()
                if not 0<stream.size<=8000000:return
                reader=DataReader(stream)
                buf=bytearray(await reader.load_async(stream.size))
                reader.read_bytes(buf)
                return buf
            source=io.BytesIO(asyncio.run(read()))
        else:
            if not art_ref and os.name!='nt':
                art_ref=subprocess.check_output(['playerctl','-p',source_app or args.player,'metadata','mpris:artUrl'],timeout=2,stderr=subprocess.DEVNULL,text=True).strip()
            import urllib.request
            from urllib.parse import urlsplit
            link=urlsplit(art_ref or '')
            if link.scheme=='file' and link.netloc in ('','localhost'):
                # Browsers on Linux save the cover to a temporary file.
                with open(urllib.request.url2pathname(link.path),'rb') as f:
                    song.art,song.inks=analyze(thumbnail(io.BytesIO(f.read(8000000))))
                return
            if args.offline or not COVERS.fullmatch(art_ref or ''):return
            class Direct(urllib.request.HTTPRedirectHandler):
                def redirect_request(self,*a):return None
            with urllib.request.build_opener(Direct).open(art_ref,timeout=4) as response:
                source=io.BytesIO(response.read(8000000))
        song.art,song.inks=analyze(thumbnail(source,spotify=bool(local and "spotify" in source_app.casefold())))
    except Exception:
        pass  # The player may have no thumbnail or disallow artwork access.

INK=np.array([ord(c)+128*k for c,k in zip(' .:-=+x%#@',[0,1,2,2,3,3,4,4,5,6])])
@lru_cache(4)
def coords(h,w):
    y,x=np.indices((h,w))
    a=(x+.5-w/2)/(.9*min(w/2,h-7))
    b=(y+.5-(h-3)/2)/(.9*(h-7)/2)
    noise=((x*43+y*71+x*y*13)%101)/101
    return a,b,noise

class Layers:
    def __init__(self):
        self.key=None
        self.start=0
        self.enabled=True
        self.wipe=True
        self.art=None
        self.inks=[]
        self.influence=True
        self.trace=0
        self.level=0
        self.time=0
        self.mix=1
        self.origin=None
        self.current=None
    def palette(self,target):
        if self.influence and self.key:target=tint(target,self.inks,self.key[1],self.level)
        if self.origin is not None and self.mix<1:
            f=self.mix*self.mix*(3-2*self.mix)
            target=[tuple(int(a+(b-a)*f+.5) for a,b in zip(old,new))
                    for old,new in zip(self.origin,target)]
        self.current=target
        return target
    def apply(self,canvas,mode,p,bass,inst):
        t=self.time
        art=self.art if self.enabled and inst else None
        if art is not None:
            a,b,noise=coords(*canvas.shape)
            edge=np.maximum(abs(a),abs(b))
            inside=(edge<1)&(noise<np.minimum(.97,5*(1-edge)))
            y,x=np.where(inside)
            sample=art[((b[y,x]+1)*art.shape[0]/2).astype(int),((a[y,x]+1)*art.shape[1]/2).astype(int)]
            lum=sample&255
            sweep=abs(b[y,x]+a[y,x]*.18+1.4-(t*.68)%2.8)<.065
            k=np.clip((lum*.036+noise[y,x]*.74+sweep*(1.3+bass)+min(1,bass)*.62).astype(int),0,9)
            if self.influence and self.inks:
                neutral=np.array([0,1,1,2,2,3,3,5,5,6])[k]
                canvas[y,x]=np.where(sample>255,ord('#')+4*128,INK[k]%128+128*neutral)
            else:canvas[y,x]=INK[k]
        if self.key is None or not self.wipe or not 0<t-self.prev<=.5:
            self.origin=None
        elif p!=self.key[1]:
            self.origin=self.current
            self.start=t
        self.key,self.prev=(mode,p),t
        self.mix=min(1,(t-self.start)/.35) if self.origin is not None else 1
