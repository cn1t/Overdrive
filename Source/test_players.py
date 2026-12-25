import os,tempfile,unittest
from types import SimpleNamespace
from pathlib import Path
from overdrive import art
from overdrive.inputs import Track
from overdrive.players import Picker,Settle,kind,tidy,WINDOW

def track(app,title='Song',artist='Band',album='',playing=True,duration=200,url=''):
    return Track(artist,title,album,duration,1,playing,None,app,url)

class Players(unittest.TestCase):
    def test_kind(self):
        for app,sort in {'Spotify.exe':'spotify','SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify':'spotify','Chrome':'browser',
                         'chrome.exe':'browser','MSEdge':'browser','OperaSoftware.OperaGXWebBrowser.1649942241':'browser',
                         '308046B0AF4A39CB':'browser','308046B0AF4A39CB;PrivateBrowsingAUMID':'browser','firefox.instance_1_9':'browser',
                         'com.github.th-ch.youtube-music':'ytmusic','YouTube Music.exe':'ytmusic',
                         'Chrome._crx_cinhimbnkkaeohfgghhklpknlkffjgod':'ytmusic','vlc.exe':'other'}.items():
            self.assertEqual(kind(app),sort,app)

    def test_browser_needs_a_sign_of_music(self):
        pick = Picker('auto',lambda:False)
        self.assertIsNone(pick([track('Chrome','Some video','Channel')]))
        self.assertTrue(pick([track('Chrome',album='Record')]).web)
        # Same browser, next song is a music video without an album.
        self.assertEqual(pick([track('Chrome','Clip')]).title,'Clip')
        self.assertIsNone(pick([]))
        self.assertIsNone(pick([track('Chrome','Some video','Channel')]))
        self.assertEqual(Picker('auto',lambda:True)([track('MSEdge')]).title,'Song')
        self.assertEqual(Picker('YTM',lambda:False)([track('MSEdge')]).title,'Song')

    def test_url(self):
        pick = Picker('auto',lambda:False)
        self.assertIsNone(pick([track('firefox.instance1',album='X',url='https://www.youtube.com/watch?v=1')]))
        self.assertIsNotNone(pick([track('firefox.instance1',url='https://music.youtube.com/watch?v=1')]))

    def test_choice(self):
        pick = Picker('auto',lambda:False)
        spotify,web = track('Spotify.exe','S'),track('Chrome','W',album='R')
        self.assertEqual(pick([web,spotify]).title,'S')
        paused = track('Spotify.exe','S',playing=False)
        self.assertEqual(pick([paused,web]).title,'W')
        self.assertEqual(pick([spotify,web]).title,'W')
        self.assertEqual(pick([paused,track('Chrome','W',album='R',playing=False)]).title,'W')
        self.assertEqual(Picker('spotify',lambda:True)([web,paused]).title,'S')

    def test_page_name_is_not_a_song(self):
        self.assertIsNone(Picker('ytmusic',lambda:True)([track('Chrome','YouTube Music','')]))

    def test_tidy(self):
        self.assertEqual(tidy('Rick Astley - Topic','Rick Astley - Never Gonna Give You Up (Official Video) [4K]'),('Rick Astley','Never Gonna Give You Up'))
        self.assertEqual(tidy('Band','Song (Remix)'),('Band','Song (Remix)'))
        self.assertEqual(tidy('Band','(Official)'),('Band','(Official)'))

    def test_window(self):
        for title in ('YouTube Music','Song - YouTube Music - Google Chrome','Song | YouTube Music - Opera'):
            self.assertTrue(WINDOW.search(title),title)
        self.assertFalse(WINDOW.search('Best YouTube Music apps - Blog'))

    def test_settle(self):
        """Recorded from Chrome: the old title appears with the new length for a second."""
        settle = Settle()
        web = lambda title,length:Track('A',title,'',length,1,True,None,'Chrome','',True)
        self.assertFalse(settle(web('One',205),0)[0])
        self.assertTrue(settle(web('One',205),1.3)[0])
        self.assertFalse(settle(web('One',213),10)[0])
        self.assertFalse(settle(web('Two',213),11)[0])
        self.assertFalse(settle(web('Two',213),12)[0])
        self.assertEqual(settle(web('Two',213),12.3)[1].title,'Two')
        self.assertEqual(settle(web('Two',214),13)[1].duration,213)
        self.assertFalse(settle(None,14)[0])
        self.assertEqual(settle(None,15.3),(True,None))

    def test_spotify_is_immediate(self):
        settle = Settle()
        self.assertTrue(settle(track('Spotify.exe'),0)[0])
        self.assertTrue(settle(track('Spotify.exe','Next'),.1)[0])
        self.assertEqual(settle(None,.2),(True,None))

    def test_cover_file(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'cover image.png'
            Image.new('RGB',(200,200),'red').save(path)
            song = SimpleNamespace(art=None,inks=[])
            art.fetch(song,SimpleNamespace(cover=None,offline=True,player='auto'),path.as_uri(),'chromium.instance7')
            self.assertIsNotNone(song.art)

    def test_cover_hosts(self):
        ok = art.COVERS.fullmatch
        self.assertTrue(ok('https://yt3.googleusercontent.com/eC9DfRcYSk4FE-fvDCJSu_4xsKdVMKxwmFTY=w544-h544-l90-rj'))
        self.assertTrue(ok('https://i.ytimg.com/vi/lYBUbBu4W08/hqdefault.jpg?sqp=-oay&rs=AMz'))
        self.assertFalse(ok('https://i.ytimg.com.evil.example/vi/lYBUbBu4W08/x.jpg'))
        self.assertFalse(ok('http://127.0.0.1/vi/lYBUbBu4W08/x.jpg'))

if __name__=='__main__':
    unittest.main()
