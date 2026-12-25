import re
import json
import base64
import zlib
import ssl
import threading
import socket
import unicodedata
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote
from functools import lru_cache

stamp = re.compile(r'\[(\d+):(\d+(?:\.\d+)?)\]')
class TimedLine(str):
    """String with optional per-token times from enhanced LRC."""
    starts = ()

def parse(raw):
    offset = re.search(r'\[offset:([+-]?\d+)\]', raw, re.I)
    shift = int(offset[1])/1000 if offset else 0
    rows = {}
    for line in raw.splitlines():
        stripped = stamp.sub('',line)
        tags = list(re.finditer(r'<(\d+):(\d+(?:\.\d+)?)>',stripped))
        content = TimedLine(re.sub(r'<\d+:\d+(?:\.\d+)?>','',stripped).strip())
        if tags:
            starts = [int(g[1])*60+float(g[2])-shift for g in tags]
            if len(starts)>=len(content.split()) and starts==sorted(starts):
                content.starts = tuple(starts)
        for m,s in stamp.findall(line):
            rows[round(int(m)*60+float(s)-shift, 4)] = content
    return sorted(rows.items())

class NotFound(Exception):
    pass

@lru_cache(1)
def bundled_roots():
    """Verified against the bundled Mozilla roots. Windows can hold an outdated root that makes a
    valid site look expired, and a standalone Linux runtime may find no system roots at all."""
    import certifi
    return ssl.create_default_context(cafile=certifi.where())

def opened(req,timeout):
    try:
        return urlopen(req,timeout=timeout)
    except URLError as exc:
        if not isinstance(exc.reason,ssl.SSLCertVerificationError):
            raise
        try:
            roots = bundled_roots()
        except ImportError:
            raise exc
        return urlopen(req,timeout=timeout,context=roots)

def fetch(url, timeout=8, headers=None, raw=False, **params):
    req = Request(url+('?'+urlencode(params) if params else ''),headers=headers or {'User-Agent':'Overdrive/3.13 (terminal lyric visualizer)'})
    try:
        with opened(req,timeout) as result:
            body = result.read(4000000)
            return body.decode('utf-8') if raw else json.loads(body)
    except HTTPError as exc:
        if exc.code==404:
            raise NotFound() from exc
        raise

# Title decorations that players add but lyric databases usually do not.
EXTRA = re.compile(r'\s*[\(\[][^\)\]]*(?:feat|ft\.|with |remaster|version|edit|mix|live|mono|stereo|explicit|clean|bonus|deluxe|demo|acoustic|instrumental|from |prod)[^\)\]]*[\)\]]', re.I)
DASH = re.compile(r'\s+[-–—]\s+.*(?:remaster|version|edit|mix|live|mono|stereo|explicit|clean|bonus|deluxe|demo|acoustic|from |single|session|take|\d{4}).*$', re.I)
FEAT = re.compile(r'\s+(?:feat\.?|ft\.?|featuring)\s+.*$', re.I)

def clean_title(title):
    return FEAT.sub('',DASH.sub('',EXTRA.sub('',title))).strip() or title.strip()

def primary_artist(artist):
    return re.split(r'\s*(?:,|;| & | x |\bfeat\.?|\bft\.?|featuring)\s*',artist,maxsplit=1,flags=re.I)[0].strip() or artist.strip()

def artist_names(artist):
    """The full name first: a comma or & can be part of it, as in 'Earth, Wind & Fire'."""
    return list(dict.fromkeys([artist.strip(),primary_artist(artist)]))

def norm(text):
    text = unicodedata.normalize('NFKD',text.casefold())
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = text.replace('&',' and ').replace('’',"'")
    return ' '.join(re.sub(r"[^\w\s]|_",'',text).split())

def similar(a,b):
    a,b = norm(a),norm(b)
    if not a or not b:
        return 0
    if a==b:
        return 1
    if a in b or b in a:
        return .9
    return SequenceMatcher(None,a,b).ratio()

def score(item,artist,title,duration):
    """Higher is better; None when the hit is not this song."""
    t = max(similar(item.get('trackName') or '',title),similar(clean_title(item.get('trackName') or ''),clean_title(title)))
    names = item.get('artistName') or ''
    a = max(similar(names,artist),similar(primary_artist(names),primary_artist(artist)))
    if t<.75 or a<.5:
        return None
    gap = abs((item.get('duration') or 0)-duration) if duration and item.get('duration') else 0
    if gap>15:
        return None
    return t*2+a-gap/10

def pick(hits,artist,title,duration):
    best = None
    for item in hits if isinstance(hits,list) else ():
        if not item.get('syncedLyrics') and not item.get('instrumental'):
            continue
        s = score(item,artist,title,duration)
        if s is not None and item.get('syncedLyrics'):
            s += .5
        if s is not None and other_version(item.get('trackName') or '',title):
            s -= 1
        if s is not None and (best is None or s>best[0]):
            best = (s,item)
    return best[1] if best else None

def result(item):
    if item.get('syncedLyrics'):
        return parse(item['syncedLyrics']), 'LRC'
    return [], 'INSTRUMENTAL'

YRC_LINE = re.compile(r'^\[(\d+),(\d+)\](.*)$')
YRC_WORD = re.compile(r'\((\d+),(\d+),\d+\)([^(]*)')

KRC_WORD = re.compile(r'<(\d+),(\d+),\d+>([^<]*)')

def parse_yrc(raw):
    """NetEase word-timed lyrics: [lineStart,lineDur](wordStart,wordDur,0)text... in ms (absolute)."""
    return word_rows(raw,YRC_WORD,relative=False)

def parse_krc(raw):
    """Kugou word-timed lyrics: [lineStart,lineDur]<offset,dur,0>text... in ms (offset relative to line)."""
    return word_rows(raw,KRC_WORD,relative=True)

def word_rows(raw,token,relative):
    lines = []
    for line in raw.splitlines():
        m = YRC_LINE.match(line.strip())
        if not m:
            continue
        start,length = int(m[1])/1000,int(m[2])/1000
        lines.append((start,start+length,[(int(ws)/1000+(start if relative else 0),text)
                                          for ws,wd,text in token.findall(m[3])]))
    return merge(lines)

def merge(lines):
    """Rows from (start, end, [(time, text)...]) in seconds. Tokens can be syllables;
    they are merged into whitespace-separated words."""
    rows = []
    for start,finish,tokens in lines:
        words,starts,cur,cur_start = [],[],'',None
        for at,text in tokens:
            if cur_start is None and text.strip():
                cur_start = at
            cur += text
            if text.endswith((' ','\u3000')) and cur.strip():
                words.append(cur.strip())
                starts.append(cur_start)
                cur,cur_start = '',None
        if cur.strip():
            words.append(cur.strip())
            starts.append(cur_start if cur_start is not None else start)
        if not words or CREDIT.match(' '.join(words)):
            continue
        content = TimedLine(' '.join(words))
        if len(content.split())==len(starts) and starts==sorted(starts):
            content.starts = tuple(starts)+(max(finish,starts[-1]+.05),)
        rows.append((round(start,4),content))
    rows.sort(key=lambda r:r[0])
    # Close each line so gaps between lines show as breaks.
    out = []
    for k,(t,line) in enumerate(rows):
        out.append((t,line))
        end = line.starts[-1] if line.starts else None
        nxt = rows[k+1][0] if k+1<len(rows) else None
        if end and (nxt is None or end<nxt-.05):
            out.append((round(end,4),TimedLine('')))
    return out

CREDIT = re.compile(r'^\s*(作词|作曲|编曲|制作人|混音|母带|和声|吉他|贝斯|鼓|lyrics?|lyricist|composer|producer|written by|arranger|mixing)\b.*?[:：]',re.I)

def word_timed(rows):
    return rows if sum(1 for _,l in rows if l.starts)>=3 else None

def drop_header(rows,artist,title):
    """Some sources open with a timed 'Title - Artist' line that nobody sings."""
    if rows:
        first = norm(rows[0][1])
        if re.search(r'\s[-–—]\s',rows[0][1]) and norm(clean_title(title)) in first and norm(primary_artist(artist)) in first:
            rows = rows[1:]
            if rows and not rows[0][1]:
                rows = rows[1:]
    return rows

def parse_lyricsplus(data):
    """LyricsPlus JSON: absolute ms per syllable. Background vocals overlap the lead, so they are left out."""
    lines = []
    for line in data.get('lyrics') or ():
        tokens = [(s['time']/1000,s.get('text') or '') for s in line.get('syllabus') or () if not s.get('isBackground')]
        if tokens:
            lines.append((line['time']/1000,(line['time']+(line.get('duration') or 0))/1000,tokens))
    return merge(lines)

class Unsure(list):
    """Rows from a catalog that files lyrics by name only: they can belong to another version."""

def agreement(rows,lines):
    """Share of the line-timed lyrics whose words are also sung about then in rows, or None when
    there is too little to compare (few lines, or a script that is not split into words)."""
    latin = lambda rs: [(t,norm(s).split()) for t,s in rs if re.search('[a-z]',norm(s))]
    known,sung = latin(lines),latin(rows)
    if len(known)<8 or len(sung)<8 or len(sung)*2<sum(1 for _,s in rows if s):
        return None
    good = 0
    for k,(t,words) in enumerate(known):
        end = known[k+1][0] if k+1<len(known) else t+5
        # A line can begin before the window and still be sung in it.
        near = [w for j,(at,ws) in enumerate(sung) if at<end+2.5 and (sung[j+1][0] if j+1<len(sung) else at+5)>t-2.5 for w in ws]
        good += sum(w in near for w in words)>=len(words)*.5
    return good/len(known)

def agrees(rows,lines):
    share = agreement(rows,lines) if isinstance(rows,Unsure) else None
    return share is None or share>=.5

def stops_early(rows,duration):
    """True when the words end long before the song does. For a hit without a trustworthy length
    that is most likely the timing of a shorter edit."""
    return bool(duration and rows) and duration-rows[-1][0]>max(60,.2*duration)

def fits_length(found,duration):
    """Spotify reports a song about 10 seconds short when it will blend into the next one
    (crossfade is at most 12), so the real recording may be longer than reported, but not shorter."""
    return not duration or not found or -3<=found-duration<=13

VERSION = re.compile(r'\b(live|remix|acoustic|instrumental|karaoke|demo|sped up|slowed|nightcore|a cappella)\b',re.I)

def other_version(found,title):
    """True when the hit is a live take, remix, etc. that the player did not name (or the reverse)."""
    kinds = lambda text: {m.lower() for m in VERSION.findall(text)}
    return kinds(found)!=kinds(title)

GUEST = re.compile(r'\s*[\(\[](?:feat|ft|featuring|with)\b[^\)\]]*[\)\]]',re.I)

def search_title(title):
    """clean_title, except that a remix or live take keeps its name; it is another recording."""
    if VERSION.search(title):
        return FEAT.sub('',GUEST.sub('',title)).strip() or title.strip()
    return clean_title(title)

def lrcred(artist,title,duration,album=''):
    """Word-timed lyrics from the open lrc.red catalog, or None. It lists every recording it has
    with album and length, so the right one can be chosen before downloading."""
    params = dict(track=search_title(title))
    if album:
        params['album'] = album
    if duration:
        params['duration'] = round(duration)
    found = []
    hits = ()
    for name in artist_names(artist):
        hits = hits or fetch('https://lrc.red/match.json',timeout=6,artist=name,**params).get('hits') or ()
    for hit in hits:
        name,length = hit.get('title') or '',hit.get('duration') or 0
        if not hit.get('isrc') or other_version(name,title) or not fits_length(length,duration):
            continue
        if score(dict(trackName=name,artistName=hit.get('artist') or ''),artist,title,0) is None:
            continue
        same = bool(album) and similar(clean_title(hit.get('album') or ''),clean_title(album))>=.9
        found.append(((same,-abs(length-duration) if duration else 0),hit['isrc']))
    for _,isrc in sorted(found,key=lambda f:f[0],reverse=True)[:3]:
        try:
            rows = word_timed(parse_ttml(fetch('https://lrc.red/s/'+quote(isrc,safe='')+'.ttml',timeout=6,raw=True)))
        except NotFound:
            continue
        if rows:
            return rows
    return None

def lyricsplus(artist,title,duration,album=''):
    """Word-timed lyrics from LyricsPlus, or None when it has none for this song.
    By default it stops at the first catalog with any lyrics, often Apple's line-timed ones, so
    the catalogs with word timing are also asked directly. The longer length covers crossfade.
    Raises when a request failed and the others found nothing: the answer is then unknown."""
    answers = {}
    def ask(job):
        try:
            answers[job] = lyricsplus_from(*job,artist,title,duration,album)
        except NotFound:
            answers[job] = None
        except Exception as exc:
            answers[job] = exc
    names,words = artist_names(artist),'qq,musixmatch-word'
    jobs = [('',10,names[0]),('',0,names[0]),(words,10,names[0])] if duration else [('',0,names[0]),(words,0,names[0])]
    if len(names)>1:
        jobs += [('',10 if duration else 0,names[1])]
    threads = [threading.Thread(target=ask,args=(job,),daemon=True) for job in jobs]
    for thread in threads:
        thread.start()
    best = failure = None
    for job,thread in zip(jobs,threads):
        thread.join()
        answer = answers[job]
        if isinstance(answer,Exception):
            failure = answer
        elif answer and (best is None or answer[0]>best[0]):
            best = answer
        if best and best[0][:2]==(True,True):
            break
    if best:
        return best[1]
    if failure:
        raise failure
    return None

def lyricsplus_from(source,extra,name,artist,title,duration,album):
    """((same album, trusted length, closeness), rows) or None."""
    params = dict(title=search_title(title),artist=name)
    if album:
        params['album'] = album
    if duration:
        params['duration'] = round(duration)+extra
    if source:
        params['source'] = source
    data = fetch('https://lyricsplus.binimum.org/v2/lyrics/get',timeout=8,**params)
    if data.get('type')!='Word':
        return None
    found = (data.get('processingTime') or {}).get('selectedSongMetadata') or {}
    length = found.get('duration') or 0
    # QQ Music hits echo a length near the requested one, so it says nothing about the recording.
    trusted = 'qq' not in ((data.get('metadata') or {}).get('source') or '').lower()
    if trusted and not fits_length(length,duration):
        return None
    if found.get('title') and found.get('artist'):
        if other_version(found['title'],title) or score(dict(trackName=found['title'],artistName=found['artist']),artist,title,0) is None:
            return None
    rows = parse_lyricsplus(data)
    # At least reject lyrics that run past the end of the song.
    if duration and rows and rows[-1][0]>duration+13:
        return None
    if not trusted and stops_early(rows,duration):
        return None
    rows = word_timed(rows)
    same = bool(album) and similar(clean_title(found.get('album') or ''),clean_title(album))>=.9
    if not rows:
        return None
    return (same,trusted,-abs(length-duration) if length and duration else 0),rows if trusted else Unsure(rows)

TTML = '{http://www.w3.org/ns/ttml}'

def clock(text):
    """TTML time: 27.395, 1:02.3 or 1:02:03.4 (optionally with a trailing s)."""
    total = 0
    for part in text.rstrip('s').split(':'):
        total = total*60+float(part)
    return total

def parse_ttml(raw):
    """Apple-style TTML. Whitespace between spans separates words; adjacent spans are syllables."""
    lines = []
    for p in ET.fromstring(raw).iter(TTML+'p'):
        tokens = []
        for span in p.findall(TTML+'span'):
            background = span.get('{http://www.w3.org/ns/ttml#metadata}role')=='x-bg'
            if span.get('begin') and not background:
                tokens.append((clock(span.get('begin')),''.join(span.itertext())))
            if tokens and (span.tail or '')[:1].isspace():
                tokens[-1] = (tokens[-1][0],tokens[-1][1].rstrip()+' ')
        if tokens and p.get('begin') and p.get('end'):
            lines.append((clock(p.get('begin')),clock(p.get('end')),tokens))
    return merge(lines)

def betterlyrics(artist,title,duration,album=''):
    """Word-timed lyrics from Better Lyrics, or None. Without an API key it only serves songs
    it has already cached, and answers 401 for the rest."""
    params = dict(s=search_title(title))
    if album:
        params['al'] = album
    if duration:
        params['d'] = round(duration)
    raw = None
    for name in artist_names(artist):
        try:
            raw = raw or fetch('https://lyrics-api.boidu.dev/getLyrics',timeout=6,a=name,**params).get('ttml')
        except HTTPError as exc:
            if exc.code!=401:
                raise
    if not raw:
        return None
    body = ET.fromstring(raw).find(TTML+'body')
    length = clock(body.get('dur')) if body is not None and body.get('dur') else 0
    if not fits_length(length,duration):
        return None
    return word_timed(parse_ttml(raw))

NETEASE = {'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64)','Referer':'https://music.163.com/'}

def netease(artist,title,duration,album=''):
    """Word-timed lyrics from NetEase Cloud Music, or None. Requires a close duration match,
    since a different edit would shift every word."""
    short,lead = search_title(title),primary_artist(artist)
    found = []
    for query in dict.fromkeys([f'{lead} {short}',f'{artist} {title}']):
        hits = fetch('https://music.163.com/api/search/get',timeout=6,headers=NETEASE,s=query,type=1,limit=10)
        for song in (hits.get('result') or {}).get('songs') or ():
            names = ' '.join(a.get('name','') for a in song.get('artists') or ())
            item = dict(trackName=song.get('name',''),artistName=names,duration=(song.get('duration') or 0)/1000)
            if not fits_length(item['duration'],duration) or other_version(item['trackName'],title):
                continue
            sc = score(item,artist,title,duration)
            if sc is not None:
                # The plain title beats 'Title (Radio Mix)', whichever length is closer.
                found.append((round(similar(item['trackName'],search_title(title)),2),sc,song['id']))
        if found:
            break
    # The same recording is often listed several times, and only some entries have lyrics.
    for _,_,song in sorted(found,reverse=True)[:3]:
        data = fetch('https://music.163.com/api/song/lyric/v1',timeout=6,headers=NETEASE,id=song,lv=1,yv=1,tv=0,rv=0)
        raw = (data.get('yrc') or {}).get('lyric') or ''
        rows = word_timed(parse_yrc(raw)) if raw else None
        if rows:
            return rows
    return None

KUGOU_KEY = bytes([64,71,97,119,94,50,116,71,81,54,49,45,206,210,110,105])
BROWSER = {'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

def kugou(artist,title,duration,album=''):
    """Word-timed lyrics (KRC) from Kugou, or None. Requires a close duration match."""
    short,lead = search_title(title),primary_artist(artist)
    def fits(item):
        if not fits_length(item['duration'],duration) or other_version(item['trackName'],title):
            return None
        return score(item,artist,title,duration)
    found = []
    # 1. The lyric index directly, by name and length.
    if duration:
        for name in dict.fromkeys([f'{artist} - {title}',f'{lead} - {short}']):
            hits = fetch('https://krcs.kugou.com/search',timeout=6,headers=BROWSER,ver=1,man='yes',client='mobi',
                         keyword=name,duration=int(duration*1000)).get('candidates') or ()
            for c in hits:
                sc = fits(dict(trackName=c.get('song',''),artistName=c.get('singer',''),duration=(c.get('duration') or 0)/1000))
                if sc is not None:
                    found.append((sc+(c.get('score') or 0)/1000,c))
            if found:
                break
    # 2. The song catalogue, then the lyric index by audio hash.
    if not found:
        for query in dict.fromkeys([f'{lead} {short}',f'{short} {lead}',short]):
            info = (fetch('http://mobilecdn.kugou.com/api/v3/search/song',timeout=6,headers=BROWSER,keyword=query,
                          page=1,pagesize=15,showtype=1).get('data') or {}).get('info') or ()
            songs = []
            for x in info:
                sc = fits(dict(trackName=x.get('songname',''),artistName=x.get('singername',''),duration=x.get('duration') or 0))
                if sc is not None:
                    songs.append((sc,x))
            for sc,x in sorted(songs,key=lambda v:-v[0])[:3]:
                hits = fetch('https://krcs.kugou.com/search',timeout=6,headers=BROWSER,ver=1,man='yes',client='mobi',
                             keyword='',duration=(x.get('duration') or 0)*1000,hash=x['hash']).get('candidates') or ()
                if hits:
                    found.append((sc,hits[0]))
                    break
            if found:
                break
    for _,c in sorted(found,key=lambda v:-v[0])[:2]:
        data = fetch('https://lyrics.kugou.com/download',timeout=6,headers=BROWSER,ver=1,client='pc',id=c['id'],
                     accesskey=c['accesskey'],fmt='krc',charset='utf8')
        blob = base64.b64decode(data.get('content') or '')
        if len(blob)<=4:
            continue
        text = zlib.decompress(bytes(v^KUGOU_KEY[i%16] for i,v in enumerate(blob[4:]))).decode('utf-8','replace')
        rows = word_timed(parse_krc(text))
        if rows:
            return rows
    return None

unreachable = set()  # Sources whose address did not resolve; skipped until restart.

def ask(source,song):
    """Rows, None for a definite miss, or the exception when the answer is unknown."""
    if source.__name__ in unreachable:
        return OSError('unreachable')
    try:
        return source(*song) or None
    except NotFound:
        return None
    except Exception as exc:
        if source is kugou and isinstance(exc,URLError) and isinstance(exc.reason,socket.gaierror):
            unreachable.add(source.__name__)
        return exc

def word_lookup(artist,title,duration,album,sources):
    """Ask the sources at the same time and take the first in order that has the song.
    Returns (rows or None, failure count)."""
    song = artist,title,duration,album
    answers = {}
    threads = [threading.Thread(target=lambda k=k,s=s:answers.update({k:ask(s,song)}),daemon=True) for k,s in enumerate(sources)]
    for thread in threads:
        thread.start()
    failed = 0
    for k,thread in enumerate(threads):
        thread.join()
        if isinstance(answers[k],Exception):
            failed += 1
        elif answers[k]:
            rows = drop_header(answers[k],artist,title)
            return Unsure(rows) if sources[k] in (netease,kugou) or isinstance(answers[k],Unsure) else rows,failed
    return None,failed

@lru_cache(60)
def lookup(artist,title,album,duration,words=True):
    """Word-timed lyrics first (lrc.red and LyricsPlus, then Better Lyrics, NetEase and Kugou), then
    line-timed ones from LRCLIB. Raises only when every request failed."""
    lines,down = None,False
    if words:
        failed = 0
        for group in ((lrcred,lyricsplus),(betterlyrics,netease,kugou)):
            rows,misses = word_lookup(artist,title,duration,album,group)
            failed += misses
            if isinstance(rows,Unsure) and lines is None:
                try:
                    lines = line_lookup(artist,title,album,duration)
                except OSError:
                    lines,down = ([],''),True
            if rows and agrees(rows,lines[0] if lines else ()):
                return rows,'WORD SYNC'
        if lines and not down:
            return lines
        words_failed = failed==5
    try:
        return line_lookup(artist,title,album,duration)
    except OSError:
        if words and not words_failed:
            return [],'NO SYNCED LYRICS'
        raise

def line_lookup(artist,title,album,duration):
    """(rows, status) from LRCLIB, with several queries from exact to loose.
    Raises OSError when every request failed."""
    short,lead = clean_title(title),primary_artist(artist)
    failures = attempts = 0
    def call(url,**params):
        nonlocal failures,attempts
        attempts += 1
        try:
            return fetch(url,**params)
        except NotFound:
            return None
        except Exception:
            failures += 1
            return None
    # 1. Exact signature; /api/get also checks external sources when LRCLIB lacks the song.
    if duration:
        for name,track in dict.fromkeys([(artist,title),(lead,short)]):
            hit = call('https://lrclib.net/api/get',timeout=12,artist_name=name,track_name=track,
                       album_name=album or '',duration=duration)
            if isinstance(hit,dict) and (hit.get('syncedLyrics') or hit.get('instrumental')) \
                    and not other_version(hit.get('trackName') or '',title) and score(hit,artist,title,duration) is not None:
                return result(hit)
    # 2. Field searches, then a free-text search.
    queries = [dict(artist_name=artist,track_name=title),dict(artist_name=lead,track_name=short),
               dict(track_name=short),dict(q=lead+' '+short)]
    seen = set()
    for params in queries:
        token = tuple(sorted(params.items()))
        if token in seen:
            continue
        seen.add(token)
        item = pick(call('https://lrclib.net/api/search',**params),artist,title,duration)
        if item:
            return result(item)
    if failures==attempts:
        raise OSError('lyrics service unreachable')
    return [], 'NO SYNCED LYRICS'

@lru_cache(60)
def genre(artist,title):
    hits = fetch('https://itunes.apple.com/search',timeout=4,term=primary_artist(artist)+' '+clean_title(title),entity='song',limit=8)
    for hit in hits['results']:
        if similar(hit['trackName'],clean_title(title))>.85 and similar(primary_artist(hit['artistName']),primary_artist(artist))>.8:
            return hit.get('primaryGenreName','')
    return ''
