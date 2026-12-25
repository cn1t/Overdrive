import os, subprocess, time, asyncio, datetime
from dataclasses import dataclass, field
from .players import Picker, Settle, WANTED

@dataclass(frozen=True)
class Track:
    artist: str
    title: str
    album: str
    duration: int
    position: float
    playing: bool
    # A fresh WinRT handle arrives on every poll; it must not make the same track look new.
    thumbnail: object = field(default=None,compare=False)
    source_app: str = ""
    url: str = field(default="",compare=False)
    web: bool = field(default=False,compare=False)

    @property
    def key(self):
        return self.artist,self.title,self.album,self.duration

FIELDS = ('playerInstance','artist','title','album','mpris:length','position','status','xesam:url','mpris:artUrl')

def linux():
    """Every MPRIS player that currently has a track."""
    raw = subprocess.check_output(['playerctl','-a','-f','\t'.join('{{'+x+'}}' for x in FIELDS),'metadata'],
                                  stderr=subprocess.DEVNULL,timeout=3,text=True,encoding='utf-8',errors='replace')
    tracks = []
    for row in raw.splitlines():
        cells = row.split('\t')
        if len(cells)!=len(FIELDS):
            continue
        app,artist,title,album,length,pos,state,url,cover = cells
        tracks.append(Track(artist,title,album,round(int(length or 0)/1e6),
                            int(pos or 0)/1e6,state=='Playing',cover or None,app,url))
    return tracks

async def windows(manager):
    """Every Windows media session that currently has a track."""
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
    tracks = []
    sessions = list(manager.get_sessions())
    for session in sessions:
        try:
            data = await session.try_get_media_properties_async()
            line = session.get_timeline_properties()
            playing = session.get_playback_info().playback_status == Status.PLAYING
        except Exception:
            if len(sessions)==1:
                raise
            continue  # One broken player must not hide the others.
        stamp = line.last_updated_time
        age = (datetime.datetime.now(stamp.tzinfo)-stamp).total_seconds()
        pos = line.position.total_seconds()
        length = round(line.end_time.total_seconds())
        if playing and 0 < age < (length or 900):
            pos += age
        tracks.append(Track(data.artist,data.title,data.album_title,length,pos,playing,getattr(data,"thumbnail",None),session.source_app_user_model_id))
    return tracks

async def monitor(player,send):
    if os.name=='nt':
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        manager = await Manager.request_async()
    pick,settle = Picker(player),Settle()
    name = WANTED.get(pick.player,pick.player.upper())
    while True:
        try:
            ready,item = settle(pick(await windows(manager) if os.name=='nt' else linux()),time.monotonic())
            if ready:
                send(item,'OPEN '+name+' / PRESS PLAY')
        except FileNotFoundError:
            send(None,'INSTALL PLAYERCTL')
            return
        except subprocess.CalledProcessError:
            send(None,'WAITING FOR '+name)
        except Exception as exc:
            send(None,'MEDIA / '+type(exc).__name__)
        await asyncio.sleep(.25)

class Meter:
    status = 'SYNTH'
    latest = None
    generation = 0
    prior = 0.
    def run(self):
        proc = audio = None
        try:
            import numpy as np
            from .audio import Analyzer
            if os.name=='nt':
                import pyaudiowpatch as p
                audio = p.PyAudio()
                dev = audio.get_default_wasapi_loopback()
                channels,rate = dev['maxInputChannels'],int(dev['defaultSampleRate'])
                stream = audio.open(format=p.paInt16,channels=channels,rate=rate,
                                    input=True,input_device_index=dev['index'],frames_per_buffer=1024)
                read = lambda: stream.read(1024,exception_on_overflow=False)
            else:
                channels,rate = 2,48000
                sink = subprocess.check_output(['pactl','get-default-sink'],text=True,stderr=subprocess.DEVNULL).strip()
                proc = subprocess.Popen(['parec','-d',sink+'.monitor','--format=s16le','--rate=48000',
                                         '--channels=2','--latency-msec=30'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                read = lambda: proc.stdout.read(4096)
            generation = -1
            while True:
                data = read()
                if len(data)!=2048*channels:
                    self.status = 'AUDIO STOPPED'
                    break
                if generation != self.generation:
                    generation = self.generation
                    analyzer = Analyzer(rate)
                analyzer.prior = self.prior
                x = np.frombuffer(data,dtype='<i2').reshape(-1,channels).mean(axis=1)/32768
                features = analyzer.feed(x)
                self.latest = (generation,time.monotonic(),features)
                self.status = 'LIVE' if analyzer.level>.0002 else 'QUIET'
        except Exception as exc:
            self.status = 'AUDIO / '+type(exc).__name__
        finally:
            if proc:
                proc.terminate()
            if audio:
                audio.terminate()
