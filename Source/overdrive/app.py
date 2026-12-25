import math,os,sys,shutil,time,threading,asyncio,argparse,zlib
from collections import Counter
from pathlib import Path
from dataclasses import dataclass,replace
from .cache import access
from . import art
from .lyrics import TimedLine
from .inputs import Meter,monitor,Track
from .lyrics import parse,lookup,word_lookup,lrcred,lyricsplus,agrees
from .meta import info as track_info,from_audio,FAMILIES
from .direction import Director
from .audio import synthetic
from .show import profile,recorded,match,base,available
from .stage import frame,ansi,cue
from .scenes import EFFECTS,DEMO as TOUR
from .show import NAMES

DEMO = [(0,'Beyond the horizon'),(4,'Rain in the wires'),(8,'Into orbit'),
        (12,'Watch it bloom'),(16,'Through the tunnel'),(20,'Over the dunes')]

def demo(t,w,h,scene=-1,offset=0,style=-1,big=True,effect=0,layers=None):
    t%=24
    mode,palette = TOUR[int(t/4)]
    return frame(w,h,t,24,'OVERDRIVE','SIGNAL TEST',DEMO,synthetic(t,36/82),'DEMO',
                 scene=mode if scene<0 else scene,offset=offset,
                 style=palette if style<0 else style,big=big,effect=effect,layers=layers)

def thread(fn,*args):
    threading.Thread(target=fn,args=args,daemon=True).start()

@dataclass(frozen=True)
class Sheet:
    rows: object = ()
    status: str = 'LOOKING UP'
    repeats: tuple = ()

def sheet(rows,status):
    counts = Counter(line.casefold() for _,line in rows if len(line)>5)
    return Sheet(rows,status,tuple(k for k,n in counts.items() if n>=2))

class Song:
    """One generation per track: late responses cannot update the next song."""
    def __init__(self,key,args,local):
        self.key = key
        self.seed = zlib.crc32(str(key[:2]).encode())
        self.tag = ''
        self.family = ''
        self.bpm = 0.
        self.director = Director(self.seed)
        self.name = None if args.auto else match(key)
        self.sheet = Sheet()
        self.cache = not args.no_cache
        self.words = not getattr(args,'no_word_sync',False)
        if local is not None:
            self.sheet = sheet(local,'LOCAL')
        elif self.name:
            self.sheet = sheet(profile(self.name)[0],'CUES')
        elif args.offline and not self.cache:
            self.sheet = Sheet(status='OFFLINE')
        else:
            thread(self.load,args.offline)
        if not self.name and (self.cache or not args.offline):
            thread(self.classify,args.offline)

    def load(self,offline):
        key = ('lyrics8',*self.key)
        try:
            hit = access(key) if self.cache else None
            if hit:
                rows = []
                for t,value,starts in hit:
                    line = TimedLine(value)
                    line.starts = tuple(starts)
                    rows.append((t,line))
                self.sheet = sheet(rows,'CACHED')
            elif offline:
                self.sheet = Sheet(status='OFFLINE')
            else:
                for wait in (2,5,10,0):
                    try:
                        self.sheet = sheet(*lookup(*self.key,words=self.words))
                        break
                    except Exception:
                        if not wait:
                            raise
                        self.sheet = Sheet(status='RETRYING LYRICS')
                        time.sleep(wait)
                settled = self.upgrade()
                if self.cache and self.sheet.rows and settled:
                    access(key,[(t,s,getattr(s,'starts',())) for t,s in self.sheet.rows])
        except Exception:
            self.sheet = Sheet(status='LOOKUP ERROR')

    def upgrade(self):
        """The main word-timed sources can time out or be briefly down, then answer at once a little
        later. Show line timing meanwhile and swap in word timing when it arrives.
        False while the answer is unknown, so the line-timed fallback is not cached."""
        if not self.words or self.sheet.status=='WORD SYNC':
            return True
        for wait in (1,5,15,40):
            time.sleep(wait)
            artist,title,album,duration = self.key
            rows,failed = word_lookup(artist,title,duration,album,(lrcred,lyricsplus))
            if rows and not agrees(rows,self.sheet.rows):
                rows = None  # Words of another version.
            if rows:
                self.sheet = sheet(rows,'WORD SYNC')
            if rows or not failed:
                return True
        return False

    def classify(self,offline):
        key = ('meta',*self.key[:2])
        try:
            hit = access(key) if self.cache else None
            if not hit and not offline:
                for wait in (3,8,0):
                    try:
                        hit = track_info(self.key[0],self.key[1],self.key[3])
                        break
                    except OSError:
                        if not wait:
                            raise
                        time.sleep(wait)
                if self.cache and hit and (hit['genre'] or hit['bpm']):
                    access(key,hit)
            if hit:
                self.tag,self.family,self.bpm = hit.get('genre',''),hit.get('family',''),hit.get('bpm',0)
        except Exception:
            pass

class State:
    current = None
    status = 'CONNECTING'
    def __init__(self,args):
        self.args = args
        self.local = parse(Path(args.lrc).read_text(encoding='utf-8-sig')) if args.lrc else None
        self.layers=art.Layers()
        self.layers.enabled=not getattr(args,"no_cover",False)
        self.layers.trace=['line','spiral','off'].index(getattr(args,'trace','line'))
        self.layers.influence=not getattr(args,'no_tint',False)
        self.layers.wipe=not getattr(args,"cuts",False)
        self.meter = Meter()
        self.paused = None
        self.selection = None

    def update(self,item,status):
        old = self.current
        now = time.monotonic()
        if not item or not item.title:
            self.current = None
            self.status = status
            return
        if old and item==old[0]:
            return
        if old and item.key==old[0].key and item.source_app==old[0].source_app:
            song = old[2]
            # Smooth sub-poll jitter while accepting seeks immediately.
            if item.playing and old[0].playing:
                predicted = old[0].position+now-old[1]
                if abs(predicted-item.position)<.14:
                    item = replace(item,position=.75*predicted+.25*item.position)
            # A browser can still show the previous cover right after a song change.
            if item.web and song.recheck and now>song.recheck:
                song.recheck = 0
                self.cover(song,item)
        else:
            self.meter.generation+=1
            song = Song(item.key,self.args,self.local)
            song.art,song.inks=art.artwork(song.name)
            self.layers.key=None
            song.recheck = now+3
            self.cover(song,item)
        self.current = (item,now,song)

    def cover(self,song,item):
        if getattr(self.args,'cover',None) or (self.layers.enabled and not getattr(self.args,"show",None) and hasattr(self.args,'cover')):
            thread(art.fetch,song,self.args,item.thumbnail,item.source_app)

    def draw(self,now,w,h,scene,offset,style,big=True,effect=0):
        snap = self.current
        if not snap:
            return frame(w,h,now%60,0,'','',[],synthetic(now,.25),self.status,scene=scene,style=style,effect=effect)
        item,stamp,song = snap
        t = max(0,item.position+(now-stamp if item.playing else 0))
        if item.duration:
            t = min(t,item.duration)
        sheet = song.sheet
        latest = self.meter.latest
        if song.name:
            features = recorded(song.name,t)
            label = 'SHOW'
        elif latest and latest[0]==self.meter.generation and now-latest[1]<.5:
            features = latest[2]
            label = self.meter.status
            if features.bpm:
                label+=f' ~{features.bpm} BPM'
        else:
            features = synthetic(t,FAMILIES.get(song.family,FAMILIES[''])['prior'] if song.family else [.87,.23,.58,.47,.68,.59][base(song.tag)])
            label = 'SYNTH' if not self.args.audio else 'SYNTH '+(self.meter.status if not latest else 'NO SIGNAL')
        live = label not in ('SHOW',) and not label.startswith('SYNTH')
        self.meter.prior = song.bpm
        if not item.playing:
            label = 'PAUSED'
            if not self.paused or self.paused[0]!=item:
                self.paused = (item,features)
            features = self.paused[1]
        else:
            self.paused = None
        # Hold a scene for two seconds to prevent rapid palette switches.
        if self.selection is None or self.selection[:2]!=(song,int(t/2)):
            self.selection = (song,int(t/2),features.energy,features.mood)
        features = replace(features,energy=self.selection[2],mood=self.selection[3])
        tag=song.tag or features.family
        rows=sheet.rows
        intensity,speed,vclock,tier=1,1,None,''
        if not song.name:
            line=cue(rows,t+offset,item.duration,item.title)[0]
            family=song.family or (from_audio(features.family) if live else '')
            look=song.director.step(t,features,family,live,line,line.casefold() in sheet.repeats)
            if scene<0:scene=look.scene
            if style<0:style=look.palette
            intensity,speed,vclock,tier=look.intensity,look.speed,look.clock,look.tier
        status = ' / '.join(filter(None,[sheet.status,label,features.section or features.mood,tag if song.tag or not tag else '~'+tag,tier]))
        self.layers.art=song.art
        self.layers.inks=song.inks
        return frame(w,h,t,item.duration,item.artist,item.title,rows,features,status,
                     tag,scene,offset,song.name,style,sheet.repeats,song.seed,intensity,speed,big,effect,self.layers,vclock=vclock)

def listen(state):
    try:
        asyncio.run(monitor(state.args.player,state.update))
    except Exception as exc:
        state.update(None,'MEDIA / '+type(exc).__name__)

def keyboard():
    if os.name=='nt':
        import msvcrt,ctypes
        kernel=ctypes.windll.kernel32
        handle=kernel.GetStdHandle(-11)
        mode=ctypes.c_ulong()
        kernel.GetConsoleMode(handle,ctypes.byref(mode))
        kernel.SetConsoleMode(handle,mode.value|4)
        return lambda: msvcrt.getwch() if msvcrt.kbhit() else '',lambda:kernel.SetConsoleMode(handle,mode.value)
    import tty,termios,select
    saved=termios.tcgetattr(0)
    tty.setcbreak(0)
    return lambda: os.read(0,1).decode(errors='ignore') if select.select([0],[],[],0)[0] else '',lambda:termios.tcsetattr(0,termios.TCSADRAIN,saved)

def scrollbars(show):
    """Classic Windows console keeps an empty vertical scrollbar even when there is nothing to
    scroll. Hide it while the show runs; show it again on exit for the normal console history."""
    if os.name!='nt':
        return
    try:
        import ctypes
        from ctypes import wintypes
        ctypes.windll.kernel32.GetConsoleWindow.restype=wintypes.HWND
        hwnd=ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowScrollBar(hwnd,3 if not show else 1,bool(show))
    except Exception:
        pass

def main():
    parser=argparse.ArgumentParser(prog='overdrive',description='Overdrive | terminal lyric visualizer')
    parser.add_argument('--no-cache',action='store_true',help='disable the on-disk song cache')
    parser.add_argument('--auto',action='store_true',help='ignore all bundled song profiles')
    parser.add_argument('--show',choices=['os','mb','fa','ac'],help='audition a saved show (needs its files in overdrive/profiles)')
    parser.add_argument('--start',type=float,default=0,help='start time for --show')
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--audio',action='store_true',help='analyze the local output mix')
    parser.add_argument('--offline',action='store_true',help='disable metadata and lyrics requests')
    parser.add_argument('--player',default='auto',help='auto (Spotify or YouTube Music), spotify, ytmusic (also accepts any browser playback) or part of a player name')
    parser.add_argument('--lrc',help='use this timed lyric file for the current song')
    parser.add_argument('--offset',type=float,default=0)
    parser.add_argument('--fps',type=int,choices=range(5,61),default=25,metavar='5-60')
    parser.add_argument('--no-big-lyrics',action='store_true',help='show captions only (B cycles phrase / single / off)')
    parser.add_argument('--lyrics',choices=['phrase','single','off'],default='phrase',help='big lyric style: several words pop in, one word, or captions only')
    parser.add_argument('--no-word-sync',action='store_true',help='skip the word-timed lyric sources, use LRCLIB only')
    parser.add_argument('--effect',choices=[e.lower() for e in EFFECTS],default='auto')
    parser.add_argument('--cover',help='local JPG or PNG for instrumental sections')
    parser.add_argument('--no-cover',action='store_true')
    parser.add_argument('--trace',choices=['line','spiral','off'],default='line')
    parser.add_argument('--no-tint',action='store_true',help='ignore cover colors')
    parser.add_argument('--cuts',action='store_true',help='disable color fades')
    args=parser.parse_args()
    if args.show and not available(args.show):parser.error('This build does not include that saved show')
    if args.cover and not Path(args.cover).is_file():parser.error('Cover file not found')
    effect=EFFECTS.index(args.effect.title())
    big=0 if args.no_big_lyrics else ['off','phrase','single'].index(args.lyrics)
    if args.start<0 or not math.isfinite(args.start) or not math.isfinite(args.offset):
        parser.error('Use a finite offset and a nonnegative start time')
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error('Run in an interactive terminal')
    try:
        state=State(args)
    except (OSError,UnicodeError) as exc:
        parser.error(str(exc))
    meter=state.meter
    if args.show:
        args.no_cache=True
        artist,title,duration={'os':('Kanye West','On Sight',156.49),
            'mb':('Kanye West',"Mama's Boyfriend",260.15),
            'ac':('Madvillain','All Caps',130.59),'fa':('Iggy Azalea','Fancy',200.06)}[args.show]
        args.auto=False
        args.offline=True
        state.update(Track(artist,title,'',duration,max(0,args.start),True),'SHOW')
    if not args.demo and not args.show:
        thread(listen,state)
        if args.audio:
            thread(meter.run)
    scene=style=-1
    offset=args.offset
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    read,restore=keyboard()
    size=None
    start=time.monotonic()
    try:
        print('\033[?1049h\033[?25l\033[2J',end='',flush=True)
        scrollbars(False)
        tidy=time.monotonic()
        while True:
            now=time.monotonic()
            key=read().lower()
            if key in ('q','\x1b'):
                break
            if key=='a':state.layers.enabled=not state.layers.enabled
            if key=='w':state.layers.trace=(state.layers.trace+1)%3
            if key=='y':state.layers.influence=not state.layers.influence
            if key=='t':state.layers.wipe=not state.layers.wipe
            if key=='b':
                big=(big+1)%3
            if key=='e':
                effect=(effect+1)%len(EFFECTS)
            if key=='r':
                effect=0
                scene=style=-1
                offset=args.offset
            if key=='v':
                scene=(scene+2)%(len(NAMES)+1)-1
            if key=='c':
                style=(style+2)%7-1
            if key in ('[',']'):
                offset=round(offset+(.1 if key==']' else -.1),2)
            w,h=shutil.get_terminal_size()
            w-=1
            if size!=(w,h) or now-tidy>2:
                scrollbars(False)
                tidy=now
            if size!=(w,h):
                sys.stdout.write('\033[2J')
                size=w,h
            if w<48 or h<17:
                print('\033[HResize to 49 x 17 or larger',end='',flush=True)
                time.sleep(.15)
                continue
            if args.show and now-start+args.start>=duration:
                break
            if args.demo:
                data=demo(now-start,w,h,scene,offset,style,big,effect,state.layers)
            else:
                data=state.draw(now,w,h,scene,offset,style,big,effect)
            sys.stdout.write(ansi(data))
            sys.stdout.flush()
            time.sleep(max(.001,1/args.fps-time.monotonic()+now))
    finally:
        print('\033[0m\033[?25h\033[?1049l',end='',flush=True)
        scrollbars(True)
        restore()

def run():
    try:
        main()
    except KeyboardInterrupt:
        pass
