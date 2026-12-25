"""Decides which media session to follow: Spotify, a YouTube Music app, or a browser playing music.

Browsers do not say which site is playing. YouTube Music fills in the album and ordinary videos do
not, but Edge drops the album, so the title of an open YouTube Music window counts as well.
"""
import os,re
from dataclasses import replace

WANTED = {'auto':'SPOTIFY OR YT MUSIC','ytmusic':'YT MUSIC'}
ALIASES = {'yt':'ytmusic','ytm':'ytmusic','youtube':'ytmusic','youtubemusic':'ytmusic','youtube-music':'ytmusic','yt-music':'ytmusic'}
# Desktop apps, and YouTube Music installed from a browser (cinhimbnkk... is its web app id).
APP = re.compile(r'you.?tube.?music|music\.youtube|cinhimbnkk|ytm|pear.?desktop',re.I)
# Firefox identifies itself with a hash of its install folder.
BROWSER = re.compile(r'chrom|msedge|opera|brave|vivaldi|firefox|thorium|librewolf|waterfox|plasma-browser|^[0-9A-F]{16}(;|$)',re.I)
WINDOW = re.compile(r'(^|[-|\u2013\u2014] )YouTube Music( [-|\u2013\u2014]|$)')
NOISE = re.compile(r'\s*[\(\[][^\)\]]*\b(?:official|lyrics?|visuali[sz]er|music video|audio|HD|HQ|4K)\b[^\)\]]*[\)\]]',re.I)

def kind(app):
    if 'spotify' in app.lower():
        return 'spotify'
    if APP.search(app):
        return 'ytmusic'
    return 'browser' if BROWSER.search(app) else 'other'

def tidy(artist,title):
    """Video uploads: 'Rick Astley - Topic', 'Rick Astley - Song (Official Video)'."""
    artist = re.sub(r'\s+- Topic$','',artist).strip()
    title = NOISE.sub('',title).strip() or title.strip()
    head,dash,rest = title.partition(' - ')
    if dash and rest.strip() and head.strip().casefold()==artist.casefold():
        title = rest.strip()
    return artist,title

def window_open():
    """True when a window currently shows YouTube Music (a background tab has no window title)."""
    if os.name!='nt':
        return False
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32')
    found = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    def look(hwnd,_):
        text = ctypes.create_unicode_buffer(512)
        if user.IsWindowVisible(hwnd) and user.GetWindowTextW(hwnd,text,512) and WINDOW.search(text.value.replace('\u200b','')):
            found.append(1)
        return not found
    user.EnumWindows.argtypes = [type(look),wintypes.LPARAM]
    user.GetWindowTextW.argtypes = [wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.EnumWindows(look,0)
    return bool(found)

class Picker:
    """Stays with the current player while it plays, so two players do not fight over the screen."""
    def __init__(self,player,window=window_open):
        self.player = ALIASES.get(player.lower(),player.lower())
        self.window = window
        self.trusted = set()
        self.app = None

    def music(self,track):
        """Whether a browser session is music rather than some other site. Remembered per browser,
        because music videos have no album and the tab may be in the background later."""
        app = track.source_app
        if 'youtube.com' in track.url and 'music.youtube.com' not in track.url:
            return False
        if app not in self.trusted and (track.album or 'music.youtube.com' in track.url or self.window()):
            self.trusted.add(app)
        return app in self.trusted

    def wants(self,track):
        app,sort = track.source_app,kind(track.source_app)
        if self.player=='auto':
            return sort in ('spotify','ytmusic') or sort=='browser' and self.music(track)
        if self.player=='ytmusic':
            return sort in ('ytmusic','browser')
        return self.player in app.lower()

    def __call__(self,tracks):
        self.trusted &= {t.source_app for t in tracks}
        found = []
        for track in tracks:
            if kind(track.source_app) in ('ytmusic','browser'):
                # A page without media details reports only its own name, with no artist.
                if not track.artist or not track.title:
                    continue
                artist,title = tidy(track.artist,track.title)
                track = replace(track,artist=artist,title=title,web=True)
            if self.wants(track):
                found.append(track)
        order = ('spotify','ytmusic','browser','other')
        found.sort(key=lambda t:(not t.playing,t.source_app!=self.app,order.index(kind(t.source_app))))
        best = found[0] if found else None
        if best:
            self.app = best.source_app
        return best

class Settle:
    """When a browser changes songs, title and length arrive separately, about a second apart.
    Waits until they stop changing, so no song starts with the length of the previous one."""
    WAIT = 1.2
    def __init__(self):
        self.last = self.pending = None
        self.since = 0

    def __call__(self,item,now):
        """(ready, item). Not ready: keep showing what was there."""
        last = self.last
        if item and last and item.web and item.key[:3]==last.key[:3] and 0<abs(item.duration-last.duration)<=2:
            item = replace(item,duration=last.duration)
        key = item.key if item else None
        web = item.web if item else bool(last and last.web)
        if web and key!=(last.key if last else None):
            if self.pending is None or self.pending[0]!=key:
                self.pending,self.since = (key,),now
            if now-self.since<self.WAIT:
                return False,None
        self.pending = None
        self.last = item
        return True,item
