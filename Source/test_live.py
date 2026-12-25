import os,tempfile,threading,unittest,time
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import numpy as np
from overdrive import app
from overdrive.stage import cue,frame,ansi,size
from overdrive.audio import Analyzer,synthetic
from overdrive.show import available,match,profile,recorded,direct
from overdrive.inputs import linux,Track
from overdrive.lyrics import parse,lookup
from overdrive.cache import access

def args(**extra):
    return SimpleNamespace(**dict(dict(offline=True,auto=True,no_cache=True,audio=True,lrc=None,connect=False),**extra))

class LiveTests(unittest.TestCase):
    def test_precision(self):
        rows=parse('[offset:100]\n[00:02.10][00:06.1]hello world\n[00:04.10]')
        self.assertEqual(rows,[(2,'hello world'),(4,''),(6,'hello world')])
        self.assertEqual(cue(rows,3.8,8)[2],'world')
        self.assertTrue(cue(rows,5,8)[-1])
        self.assertEqual(cue(rows,2.1,8)[2],'hello')
        enhanced=parse('[00:01]<00:01>slow <00:04>fast<00:05>')
        self.assertEqual(cue(enhanced,3.9,5)[2],'slow')
        self.assertEqual(cue(enhanced,4.01,5)[2],'fast')

    def test_render(self):
        for w,h in [(48,17),(96,27),(128,36)]:
            for n in range(6):
                data=app.demo(n*2,w,h,n%5,style=n)
                self.assertIn('OVERDRIVE',ansi(data))
                self.assertEqual(len(data[0]),h)
                self.assertTrue(all(size(''.join(row))==w for row in data[0]))
            data=frame(w,h,1,30,'\033[2J','テスト',[(0,'世界 café 🎵')],synthetic(1),'TEST')
            self.assertNotIn('\033[2J',ansi(data))
            self.assertIn('世界',ansi(data))

    @unittest.skipUnless(all(map(available,('os','fa','mb'))),'saved shows are not in the public repository')
    def test_profiles(self):
        self.assertEqual(match(('Kanye West','On Sight','Yeezus',156)),'os')
        self.assertIsNone(match(('Kanye West','On Sight','',199)))
        self.assertIsNone(match(('Other','On Sight','',156)))
        for key in ('os','fa','mb'):
            rows,frames=profile(key)
            self.assertEqual(len(recorded(key,20).bands),48)
            for t,_ in rows:
                frame(96,27,t,len(frames)/24,'A','B',rows,recorded(key,t),'SHOW',profile=key)
        self.assertEqual(direct('os',81,False,'',.5,False,0),(1,1))
        self.assertEqual(direct('fa',45,False,'',.5,False,0),(4,4))

    def test_analyzer(self):
        for rate in [44100,48000]:
            a=Analyzer(rate)
            self.assertEqual(a.feed(np.zeros(1024)).bass,0)
            for i in range(8):
                out=a.feed(np.sin((np.arange(1024)+1024*i)*2*np.pi*90/rate)*.2)
            self.assertGreater(out.bass,.9)
            self.assertEqual(len(out.bands),48)
            for i in range(100):
                out=a.feed(np.zeros(1024))
            self.assertLess(out.energy,.25)

    def test_late_lyrics(self):
        pending=threading.Event()
        def fetch(artist,*unused,**kw):
            if artist=='Slow':
                pending.wait(2)
            return [(0,artist)],'LRC'
        with patch('overdrive.app.lookup',side_effect=fetch),patch('overdrive.app.word_lookup',return_value=(None,0)),patch('overdrive.app.track_info',return_value=dict(genre='Pop',family='pop',bpm=0)):
            s=app.State(args(offline=False))
            s.update(Track('Slow','First','',30,1,True),'')
            s.update(Track('Fast','Second','',30,2,True),'')
            song=s.current[2]
            pending.set()
            for _ in range(100):
                if song.sheet.rows:
                    break
                time.sleep(.005)
            self.assertEqual(song.sheet.rows,[(0,'Fast')])

    def test_pause_seek_track(self):
        s=app.State(args())
        s.update(Track('A','test','',76,40,False),'')
        self.assertEqual(ansi(s.draw(50,96,27,-1,0,-1)),ansi(s.draw(100,96,27,-1,0,-1)))
        s.update(Track('A','test','',76,3,True),'')
        self.assertIn('00:03',ansi(s.draw(time.monotonic(),96,27,-1,0,-1)))
        s.update(Track('B','Next','',76,0,True),'')
        self.assertIn('NEXT',ansi(s.draw(time.monotonic(),96,27,-1,0,-1)))
        self.assertEqual(s.meter.generation,2)

    def test_pause_ignores_other_audio(self):
        s=app.State(args())
        s.update(Track('A','test','',76,40,False,object()),'')
        first=ansi(s.draw(50,96,27,-1,0,-1))
        loud=Analyzer(48000)
        for i in range(40):
            f=loud.feed(np.sin((np.arange(1024)+1024*i)*2*np.pi*90/48000)*.5)
        s.meter.latest=(s.meter.generation,50.1,f)
        s.update(Track('A','test','',76,40,False,object()),'')
        self.assertEqual(first,ansi(s.draw(50.2,96,27,-1,0,-1)))

    @patch('overdrive.inputs.subprocess.check_output',return_value='spotify\tTest\tSong\tAlbum\t120000000\t21500000\tPlaying\t\t\nchromium.instance7\tA\tB\t\t\t\tPaused\thttps://music.youtube.com/watch\tfile:///tmp/x\n')
    def test_linux(self,mock):
        first,second=linux()
        self.assertEqual((first.position,first.source_app,first.playing),(21.5,'spotify',True))
        self.assertEqual((second.duration,second.playing,second.thumbnail),(0,False,'file:///tmp/x'))

    @patch('overdrive.lyrics.fetch',return_value=[dict(trackName='Song',artistName='Test',duration=120,syncedLyrics='[00:02]Test')])
    def test_lookup(self,mock):
        self.assertEqual(lookup('Test','Song','',120,words=False)[0],[(2,'Test')])

    def test_fuzzy_lookup(self):
        hits=[dict(trackName='Other Song',artistName='Band',duration=200,syncedLyrics='[00:01]No'),
              dict(trackName='Yesterday',artistName='The Beatles',duration=127,syncedLyrics='[00:03]Yes')]
        def fake(url,**params):
            if url.endswith('/get'):
                from overdrive.lyrics import NotFound
                raise NotFound()
            return hits
        with patch('overdrive.lyrics.fetch',side_effect=fake):
            self.assertEqual(lookup('The Beatles','Yesterday - Remastered 2009','Help!',125,words=False)[0],[(3,'Yes')])

    def test_yrc(self):
        from overdrive.lyrics import parse_yrc
        raw='{"t":0,"c":[{"tx":"credits"}]}\n[0,900](0,400,0)作词 : (400,500,0)Someone\n[1000,2000](1000,300,0)Creep(1300,400,0)ing (1700,500,0)around(2200,800,0)!\n[5000,1000](5000,1000,0)Next'
        rows=parse_yrc(raw)
        self.assertEqual(rows[0][1],'Creeping around!')
        self.assertEqual(rows[0][1].starts,(1.0,1.7,3.0))
        self.assertEqual(rows[1],(3.0,''))
        self.assertEqual(cue(rows,1.5,10)[2],'Creeping')
        self.assertEqual(cue(rows,2.5,10)[2],'around!')
        self.assertTrue(cue(rows,3.5,10)[-1])

    def test_krc(self):
        from overdrive.lyrics import parse_krc
        raw='[ar:Future]\n[language:abc]\n[10808,2104]<0,192,0>You <192,48,0>heard <240,159,0>spit <399,225,0>it <1743,361,0>yo\n[20000,500]<0,500,0>Next'
        rows=parse_krc(raw)
        self.assertEqual(rows[0][1],'You heard spit it yo')
        self.assertEqual(rows[0][1].starts[:5],(10.808,11.0,11.048,11.207,12.551))
        self.assertEqual(cue(rows,12.0,30)[2],'it')
        self.assertEqual(cue(rows,12.6,30)[2],'yo')

    def test_lyricsplus(self):
        from overdrive.lyrics import lyricsplus
        def syl(*parts):
            return [dict(time=t,duration=100,text=x,**(dict(isBackground=True) if bg else {})) for t,x,bg in parts]
        def reply(length=100,title='Song'):
            return dict(type='Word',processingTime=dict(selectedSongMetadata=dict(title=title,artist='Band',duration=length)),lyrics=[
                dict(time=1000,duration=2000,syllabus=syl((1000,'e',0),(1300,'nough ',0),(1700,'now',0),(1500,'(hey)',1))),
                dict(time=5000,duration=500,syllabus=syl((5000,'Two',0))),
                dict(time=6000,duration=500,syllabus=syl((6000,'Three',0)))])
        with patch('overdrive.lyrics.fetch',return_value=reply()):
            rows=lyricsplus('Band','Song',100)
            self.assertEqual(rows[0],(1,'enough now'))
            self.assertEqual(rows[0][1].starts,(1.0,1.7,3.0))
            self.assertEqual(rows[1],(3,''))
        for bad in (reply(length=115),reply(length=90),reply(title='Song (Live)'),reply(title='Unrelated'),dict(reply(),type='Line')):
            with patch('overdrive.lyrics.fetch',return_value=bad):
                self.assertIsNone(lyricsplus('Band','Song',100))

    def test_lyricsplus_word_catalogs(self):
        from overdrive.lyrics import lyricsplus,NotFound
        word=dict(type='Word',lyrics=[dict(time=n*1000,duration=500,syllabus=[dict(time=n*1000,text='hey')]) for n in range(1,4)])
        def fake(default,direct):
            def run(url,source='',**params):
                out=direct if source else default
                if isinstance(out,Exception):raise out
                return out
            return patch('overdrive.lyrics.fetch',side_effect=run)
        for default in (dict(type='Line'),TimeoutError()):
            with fake(default,word):
                self.assertEqual(lyricsplus('A','B',10)[0],(1,'hey'))
        with fake(dict(type='Line'),NotFound()):
            self.assertIsNone(lyricsplus('A','B',10))
        with fake(TimeoutError(),NotFound()),self.assertRaises(TimeoutError):
            lyricsplus('A','B',10)

    def test_crossfade_length(self):
        from overdrive.lyrics import lyricsplus
        def reply(length,album,text):
            return dict(type='Word',processingTime=dict(selectedSongMetadata=dict(title='B',artist='A',duration=length,album=album)),
                        lyrics=[dict(time=n*1000,duration=500,syllabus=[dict(time=n*1000,text=text)]) for n in range(1,4)])
        # Reported 200, really 210: the right album wins over a closer length.
        def run(url,duration=0,**params):
            return reply(210,'Album','right') if duration==210 else reply(201,'Hits','wrong')
        with patch('overdrive.lyrics.fetch',side_effect=run):
            self.assertEqual(lyricsplus('A','B',200,'Album')[0],(1,'right'))

    def test_lrcred_picks_recording(self):
        from overdrive.lyrics import lrcred
        ttml='<tt xmlns="http://www.w3.org/ns/ttml"><body><div>'+''.join(f'<p begin="{n}.0" end="{n}.9"><span begin="{n}.0" end="{n}.9">%s</span></p>' for n in range(1,4))+'</div></body></tt>'
        hits=[dict(isrc='LIVE',title='Song (Live)',artist='A',album='Album',duration=200),
              dict(isrc='HITS',title='Song',artist='A',album='Hits',duration=201),
              dict(isrc='GOOD',title='Song',artist='A',album='Album',duration=210),
              dict(isrc='LONG',title='Song',artist='A',album='Album',duration=260)]
        def run(url,raw=False,**params):
            return ttml.replace('%s',url.split('/')[-1].split('.')[0]) if raw else dict(hits=hits)
        with patch('overdrive.lyrics.fetch',side_effect=run):
            self.assertEqual(lrcred('A','Song',200,'Album')[0],(1,'GOOD'))
            self.assertEqual(lrcred('A','Song (Live)',200,'Album')[0],(1,'LIVE'))

    def test_search_title(self):
        from overdrive.lyrics import search_title
        self.assertEqual(search_title("I Don't Like (Remix) (feat. X)"),"I Don't Like (Remix)")
        self.assertEqual(search_title('Yesterday - Remastered 2009'),'Yesterday')
        self.assertEqual(search_title('OK (feat. Don Toliver)'),'OK')

    def test_netease_prefers_plain_title(self):
        from overdrive.lyrics import netease
        songs=[dict(id=1,name='Song (Radio Mix)',artists=[dict(name='A')],duration=200000),
               dict(id=2,name='Song',artists=[dict(name='A')],duration=209000),dict(id=3,name='Song',artists=[dict(name='A')],duration=210000)]
        yrc='\n'.join(f'[{n}000,500]({n}000,500,0)hey' for n in range(1,4))
        def run(url,**params):
            if 'search' in url:return dict(result=dict(songs=songs))
            return dict(yrc=dict(lyric=yrc)) if params['id']==3 else {}
        with patch('overdrive.lyrics.fetch',side_effect=run):
            self.assertEqual(netease('A','Song',200)[0],(1,'hey'))

    def test_upgrade(self):
        timed=parse('[00:01]<00:01>a <00:02>b')
        song=app.Song(('A','B','',9),args(),None)
        song.words=True
        def run(*answers):
            song.sheet=app.sheet([(0,'line')],'LRC')
            with patch('overdrive.app.word_lookup',side_effect=answers),patch('overdrive.app.time.sleep'):
                return song.upgrade(),song.sheet.status
        self.assertEqual(run((None,1),(timed,0)),(True,'WORD SYNC'))
        self.assertEqual(run((None,0)),(True,'LRC'))
        self.assertEqual(run(*[(None,1)]*4),(False,'LRC'))

    def test_ttml(self):
        from overdrive.lyrics import parse_ttml
        raw='''<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttm="http://www.w3.org/ns/ttml#metadata"><body dur="1:40"><div>
        <p begin="1:01.5" end="1:04"><span begin="1:01.5" end="1:02">e</span><span begin="1:02" end="1:02.5">nough</span> <span begin="1:03" end="1:04">now</span> <span ttm:role="x-bg"><span begin="1:02" end="1:03">hey</span></span></p>
        </div></body></tt>'''
        rows=parse_ttml(raw)
        self.assertEqual(rows[0],(61.5,'enough now'))
        self.assertEqual(rows[0][1].starts,(61.5,63.0,64.0))

    def test_band_name_with_comma(self):
        """'Earth, Wind & Fire' is one band. QQ Music holds the short edit and echoes any length."""
        from overdrive.lyrics import lyricsplus,artist_names
        self.assertEqual(artist_names('Earth, Wind & Fire'),['Earth, Wind & Fire','Earth'])
        self.assertEqual(artist_names('Skepta'),['Skepta'])
        def answer(source,length,last):
            words = lambda t:dict(time=t,duration=900,syllabus=[dict(time=t,duration=400,text='Hey '),dict(time=t+400,duration=500,text='you')])
            return dict(type='Word',metadata=dict(source=source),lyrics=[words(t) for t in (1000,3000,5000,last)],
                        processingTime=dict(selectedSongMetadata=dict(title="Let's Groove",artist='Earth, Wind & Fire',album='Raise!',duration=length)))
        short,full = answer('QQ Music',340,235000),answer('Apple',339,337000)
        song = "Let's Groove",334,'Raise!'
        with patch('overdrive.lyrics.fetch',side_effect=lambda url,artist,**kw:full if artist=='Earth, Wind & Fire' else short):
            self.assertGreater(lyricsplus('Earth, Wind & Fire',*song)[-1][0],330)
        with patch('overdrive.lyrics.fetch',return_value=short):
            self.assertIsNone(lyricsplus('Earth, Wind & Fire',*song))
            self.assertIsNotNone(lyricsplus('Earth, Wind & Fire',"Let's Groove",240,'Raise!'))

    def test_words_of_another_version(self):
        """NetEase files the original's words under Dwele's 'Hold On' remix."""
        from overdrive import lyrics as L
        def rows(kind,text,shift=0,starts=True):
            out = kind()
            for n in range(12):
                line = L.TimedLine(text.format('abcdefghijkl'[n]*3))
                line.starts = (n*4+shift,n*4+shift+1) if starts else ()
                out.append((n*4+shift,line))
            return out
        good,other = rows(L.Unsure,'{0} hello again {0}x'),rows(L.Unsure,'softly raining {0}')
        lines = rows(list,'{0} hello again {0}x',.4,False)
        self.assertTrue(L.agrees(good,lines))
        self.assertFalse(L.agrees(other,lines))
        self.assertFalse(L.agrees(rows(L.Unsure,'{0} {0}x hey',30),rows(list,'{0} {0}x hey')))
        self.assertTrue(L.agrees(list(other),lines))
        self.assertTrue(L.agrees(other,[]))
        for found,status in ((good,'WORD SYNC'),(other,'LRC')):
            with patch('overdrive.lyrics.word_lookup',side_effect=[(None,0),(found,0)]),patch('overdrive.lyrics.line_lookup',return_value=(lines,'LRC')):
                self.assertEqual(lookup('Dwele','Hold On - Remix '+status,'',50)[1],status)

    def test_source_order(self):
        from overdrive import lyrics
        from urllib.error import HTTPError
        timed=parse('[00:01]<00:01>a <00:02>b')
        calls=[]
        def source(name,out):
            def run(*song):
                calls.append(name)
                if isinstance(out,Exception):raise out
                return out
            return run
        with patch.multiple(lyrics,lrcred=source('red',None),lyricsplus=source('plus',lyrics.NotFound()),betterlyrics=source('better',None),
                            kugou=source('kugou',OSError()),netease=source('netease',timed)):
            self.assertEqual(lookup('Order','Test','',50),(timed,'WORD SYNC'))
        self.assertEqual((set(calls[:2]),set(calls[2:])),({'red','plus'},{'better','kugou','netease'}))
        with patch('overdrive.lyrics.fetch',side_effect=HTTPError('','401','',None,None)) as fetch:
            fetch.side_effect.code=401
            self.assertIsNone(lyrics.betterlyrics('Order','Test',50))
        rows=[(0,'Song (Live) - Band'),(1,''),(5,'Real line')]
        self.assertEqual(lyrics.drop_header(rows,'Band','Song'),[(5,'Real line')])

    def test_lookup_offline_raises(self):
        with patch('overdrive.lyrics.fetch',side_effect=OSError('down')):
            with self.assertRaises(OSError):
                lookup('Nobody','Nothing Here','',99)

    def test_cached(self):
        with tempfile.TemporaryDirectory(dir='.') as tmp,patch('overdrive.cache.path',return_value=Path(tmp)/'test.db'):
            key=('lyrics8','Me','Song','',5)
            access(key,[[0,'Hello world',[0,4]]])
            song=app.Song(key[1:],args(no_cache=False),None)
            for _ in range(100):
                if song.sheet.rows:
                    break
                time.sleep(.004)
            self.assertEqual(song.sheet.status,'CACHED')
            self.assertEqual(cue(song.sheet.rows,3.8,5)[2],'Hello')
            self.assertEqual(access(key)[0][0],0)
            time.sleep(.01)

class Readability(unittest.TestCase):
    def test_instrumental(self):
        for rows,t in [([],0),([(10,'Hi')],5),([(0,'Hey'),(4,'')],4.1),([(0,'Hello')],8),(parse('[00:01]<00:01>yes<00:02>'),2.1)]:
            self.assertEqual(cue(rows,t,30,'MY SONG')[2],'')
    def test_short_gap_holds_line(self):
        rows=parse('[00:01]<00:01>first <00:02>line<00:03>\n[00:03]\n[00:03.6]<00:03.6>next <00:04>one<00:05>\n[00:05]\n[00:08]<00:08>later<00:09>')
        for t in (3.0,3.3,3.59):
            line,j,word,_,_,gap=cue(rows,t,20)
            self.assertEqual((line,j,word,gap),('first line',1,'line',False))
        self.assertEqual(cue(rows,3.6,20)[2],'next')
        self.assertTrue(cue(rows,5.1,20)[-1])
        self.assertTrue(cue(rows,.5,20)[-1])
        self.assertTrue(cue(rows,9.1,20)[-1])
        with patch('overdrive.stage.canvas_for',wraps=__import__('overdrive.stage',fromlist=['x']).canvas_for) as render:
            data=frame(96,27,3.3,20,'A','T',rows,synthetic(3.3),'TEST')
        self.assertEqual([w[0] for w in render.call_args.kwargs['words']],['FIRST','LINE'])
        caption=''.join(data[0][23])
        self.assertIn('FIRST LINE',caption)
        self.assertNotIn('INSTRUMENTAL',caption)
    def test_hide(self):
        data=frame(96,27,1,100,'artist','Title',[(0,'Reading this')],synthetic(1),'TEST',big=False)
        blank=frame(96,27,1,100,'artist','Title',[],synthetic(1),'TEST')
        self.assertEqual(data[0][2:22],blank[0][2:22])
        self.assertIn('READING THIS',''.join(data[0][23]))
    def test_fast_word(self):
        from overdrive.stage import canvas_for
        with patch('overdrive.stage.canvas_for',wraps=canvas_for) as render:
            frame(96,27,.19,1,'A','T',[(0,'quick words fast now')],synthetic(.19),'TEST')
            self.assertEqual(render.call_args.args[-1],0)

class Layers(unittest.TestCase):
    def test_spiral(self):
        from overdrive.stage import spiral
        for w,h in [(48,17),(97,28),(162,51)]:
            dots=list(spiral(w,h,3,.6,.5))
            self.assertGreater(len(dots),45)
            self.assertNotEqual(dots,list(spiral(w,h,4,.6,.5)))
            self.assertTrue(all(0<=x<w and 2<=y<h-5 for x,y,_ in dots))
    def test_word_layer(self):
        from overdrive.stage import canvas_for
        def letters(t,motion):
            return canvas_for(96,27,t,0,0,np.zeros(48),0,1,'ECHO',motion)
        # A glint changes ink but never removes the letter strokes.
        mask=lambda a: ((a%128==35)|(a%128==64)) & (a//128>=5)
        still=letters(1.09,0)
        lit=letters(1.09,1)
        self.assertTrue(np.array_equal(mask(still),mask(lit)))
        self.assertTrue(np.any(still!=lit))
        self.assertTrue(np.array_equal(still[mask(still)],letters(1.5,0)[mask(still)]))

class Scenes(unittest.TestCase):
    def test_combinations(self):
        from overdrive.show import NAMES
        from overdrive.scenes import EFFECTS
        from overdrive.stage import canvas_for
        for w,h in [(48,17),(114,33)]:
            for n in range(len(NAMES)):
                results=set()
                for fx in range(1,len(EFFECTS)):
                    img=canvas_for(w,h,3.54,.8,.82,np.linspace(0,1,48),4,n,'',0,fx)
                    self.assertTrue(np.all(img[:2]==32))
                    self.assertTrue(np.all(img[h-5:]==32))
                    self.assertLess(img.max(),1024)
                    results.add(img.tobytes())
                self.assertEqual(len(results),4)
    def test_scene_tour(self):
        from overdrive.show import NAMES
        for i in range(6):
            self.assertIn(NAMES[i+5],ansi(app.demo(i*4+.2,96,27)))
