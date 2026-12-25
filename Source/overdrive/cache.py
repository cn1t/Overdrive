"""Private per-user cache. A cache failure must never interrupt the show."""
from contextlib import closing
from pathlib import Path
import sqlite3
import time
import os,json

def path():
    base = os.environ.get('LOCALAPPDATA' if os.name=='nt' else 'XDG_CACHE_HOME')
    return (Path(base) if base else Path.home()/'.cache')/'overdrive'/'songs.sqlite3'

def access(key, value=None):
    try:
        db = path()
        db.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with closing(sqlite3.connect(db,timeout=.25)) as con, con:
            con.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, payload TEXT, stamp REAL)')
            if value is not None:
                con.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)',
                            (json.dumps(key),json.dumps(value),time.time()))
                con.execute('DELETE FROM cache WHERE key IN (SELECT key FROM cache ORDER BY stamp DESC LIMIT -1 OFFSET 512)')
            else:
                hit = con.execute('SELECT payload FROM cache WHERE key=? AND stamp>?',
                                  (json.dumps(key),time.time()-30*86400)).fetchone()
                if hit:
                    return json.loads(hit[0])
    except (OSError,sqlite3.Error,ValueError,TypeError):
        return None
