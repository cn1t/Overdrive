"""Online track metadata: genre (iTunes + Deezer) and an optional BPM hint (Deezer).

Nothing here is required. Every lookup is best effort and returns empty values on failure.
"""
from functools import lru_cache
from .lyrics import fetch, clean_title, primary_artist, similar

# Each family is a visual personality. prior: typical arousal 0..1.
# bias: shifts the tame/intense thresholds (positive = tames sooner).
# palette: default palette index in "flow" (STYLES: Rupture, Mist, Amber, Jade, Candy, Neon).
# scenes: preferred scenes in "flow" (NAMES indices).
FAMILIES = {
    'ambient':    dict(prior=.18,bias=.12,palette=1,scenes=(1,7,10,8,5)),
    'classical':  dict(prior=.22,bias=.12,palette=1,scenes=(1,8,7,10,5)),
    'folk':       dict(prior=.34,bias=.08,palette=2,scenes=(10,1,5,8,7)),
    'jazz':       dict(prior=.36,bias=.07,palette=3,scenes=(1,8,7,3,10)),
    'soul':       dict(prior=.46,bias=.03,palette=3,scenes=(10,8,1,7,3)),
    'indie':      dict(prior=.46,bias=.02,palette=1,scenes=(5,8,7,1,10)),
    'pop':        dict(prior=.58,bias=0.,palette=4,scenes=(4,8,5,7,2)),
    'latin':      dict(prior=.64,bias=-.03,palette=4,scenes=(4,8,5,0,7)),
    'hip-hop':    dict(prior=.60,bias=-.02,palette=2,scenes=(3,6,5,0,9)),
    'electronic': dict(prior=.68,bias=-.05,palette=5,scenes=(5,0,9,6,4)),
    'rock':       dict(prior=.72,bias=-.05,palette=0,scenes=(9,2,6,0,3)),
    'metal':      dict(prior=.86,bias=-.10,palette=0,scenes=(2,9,6,0,3)),
    '':           dict(prior=.50,bias=0.,palette=-1,scenes=(5,0,9,6,4,8)),
}

# Most specific first: "pop punk" is rock, "dance pop" is pop, "trip hop" is electronic.
RULES = [
    ('metal',('metal','hardcore','grindcore','industrial','deathcore')),
    ('rock',('punk','grunge','emo','post-hardcore')),
    ('electronic',('trip hop','trip-hop','electro','edm','house','techno','trance','dubstep','drum','bass music',
                   'breakbeat','garage','synthwave','hardstyle','dance','club','idm','downtempo','phonk')),
    ('hip-hop',('hip hop','hip-hop','hiphop','rap','trap','drill','grime')),
    ('soul',('r&b','rnb','soul','funk','reggae','gospel','motown','neo soul','dancehall')),
    ('latin',('latin','reggaeton','salsa','bachata','cumbia','afro','samba','bossa')),
    ('jazz',('jazz','blues','lounge','swing','easy listening','vocal')),
    ('classical',('classical','opera','orchestral','soundtrack','score','baroque','piano','instrumental')),
    ('ambient',('ambient','new age','meditation','chill','lo-fi','lofi','sleep','relax')),
    ('folk',('folk','singer','songwriter','acoustic','country','americana','bluegrass')),
    ('rock',('rock',)),
    ('indie',('alternative','indie','shoegaze','dream pop','bedroom')),
    ('pop',('pop','disco','schlager','variet')),
]

def family(*genres):
    """Vote over genre strings; earlier strings break ties."""
    votes = {}
    for rank,text in enumerate(g for g in genres if g):
        low = text.casefold()
        for name,words in RULES:
            if any(w in low for w in words):
                votes[name] = votes.get(name,0)+1-rank*.01
                break
    return max(votes,key=votes.get) if votes else ''

def from_audio(vote):
    """Map the analyzer's texture vote to a family when no catalog genre exists."""
    return {'dance':'electronic'}.get(vote,vote or '')

def _itunes(artist,title):
    hits = fetch('https://itunes.apple.com/search',timeout=5,term=primary_artist(artist)+' '+clean_title(title),
                 entity='song',limit=10)
    best = None
    for hit in hits.get('results',()):
        s = similar(hit.get('trackName',''),clean_title(title))+similar(primary_artist(hit.get('artistName','')),primary_artist(artist))
        if s>1.6 and (best is None or s>best[0]):
            best = (s,hit.get('primaryGenreName',''))
    return best[1] if best else ''

def _deezer(artist,title,duration):
    query = f'artist:"{primary_artist(artist)}" track:"{clean_title(title)}"'
    hits = fetch('https://api.deezer.com/search',timeout=5,q=query,limit=10).get('data',())
    best = None
    for hit in hits:
        s = similar(hit.get('title',''),clean_title(title))+similar((hit.get('artist') or {}).get('name',''),primary_artist(artist))
        if duration and hit.get('duration'):
            s -= min(1,abs(hit['duration']-duration)/20)
        if s>1.5 and (best is None or s>best[0]):
            best = (s,hit)
    if not best:
        return [],0.
    hit = best[1]
    bpm = 0.
    try:
        bpm = float(fetch(f'https://api.deezer.com/track/{hit["id"]}',timeout=5).get('bpm') or 0)
    except Exception:
        pass
    genres = []
    try:
        album = fetch(f'https://api.deezer.com/album/{hit["album"]["id"]}',timeout=5)
        genres = [g['name'] for g in (album.get('genres') or {}).get('data',())]
    except Exception:
        pass
    return genres,bpm

@lru_cache(60)
def info(artist,title,duration=0):
    """Returns dict(genre=display string, family=key of FAMILIES, bpm=float or 0)."""
    apple = deezer = ''
    genres,bpm,errors = [],0.,0
    try:
        apple = _itunes(artist,title)
    except Exception:
        errors += 1
    try:
        genres,bpm = _deezer(artist,title,duration)
        deezer = genres[0] if genres else ''
    except Exception:
        errors += 1
    if errors==2:
        raise OSError('metadata services unreachable')
    if not 50<=bpm<=220:
        bpm = 0.
    return dict(genre=apple or deezer,family=family(apple,*genres),bpm=round(bpm,1))
