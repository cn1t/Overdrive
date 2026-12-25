import unittest
import numpy as np
from dataclasses import replace
from overdrive.meta import family
from overdrive.direction import Director,TAME_SCENES,DRIVE_SCENES
from overdrive.audio import synthetic,Analyzer
from overdrive.stage import phrase,layout,frame,ansi

class Genres(unittest.TestCase):
    def test_family(self):
        for genres,want in [(('Hip-Hop/Rap',),'hip-hop'),(('R&B/Soul',),'soul'),(('Singer/Songwriter',),'folk'),
                            (('Alternative Rock',),'rock'),(('Alternative','Rock'),'indie'),(('Metal',),'metal'),(('Electro',),'electronic'),
                            (('Pop',),'pop'),(('Dance',),'electronic'),(('Alternative',),'indie'),((),'')]:
            self.assertEqual(family(*genres),want,genres)

class Directing(unittest.TestCase):
    def run_level(self,d,start,level,fam='pop',seconds=20,section=''):
        f=replace(synthetic(0),arousal=level,valence=.5,section=section)
        look=None
        for k in range(int(seconds*10)):
            look=d.step(start+k/10,f,fam,True,'')
        return look
    def test_tiers(self):
        d=Director(3)
        calm=self.run_level(d,0,.15)
        self.assertEqual(calm.tier,'tame')
        self.assertIn(calm.palette,(1,3))
        self.assertIn(calm.scene,TAME_SCENES)
        loud=self.run_level(d,20,.95)
        self.assertEqual(loud.tier,'drive')
        self.assertIn(loud.scene,DRIVE_SCENES)
        self.assertGreater(loud.intensity,calm.intensity)
        self.assertGreater(loud.speed,calm.speed)
    def test_no_flicker(self):
        d=Director(1)
        self.run_level(d,0,.5)
        tiers=set()
        for k in range(300):
            f=replace(synthetic(0),arousal=.5+.2*(-1)**k)
            tiers.add(d.step(20+k/10,f,'pop',True,'').tier)
        self.assertEqual(tiers,{'flow'})
    def test_clock_continuous(self):
        d=Director(2)
        self.run_level(d,0,.1,seconds=10)
        before=d.clock
        look=self.run_level(d,10,.95,seconds=.2)
        self.assertLess(look.clock-before,.5)
    def test_genre_bias(self):
        self.assertEqual(self.run_level(Director(),0,.42,'ambient').tier,'tame')
        self.assertEqual(self.run_level(Director(),0,.42,'metal').tier,'flow')

class Arousal(unittest.TestCase):
    def test_quiet_vs_loud(self):
        rate=48000
        a=Analyzer(rate)
        rng=np.random.default_rng(1)
        def feed(seconds,amp,hits):
            for i in range(int(seconds*rate/1024)):
                n=np.arange(1024)+i*1024
                x=amp*np.sin(2*np.pi*220*n/rate)
                if hits:
                    x=x+amp*1.5*np.exp(-30*((n/rate)%(60/128)))*rng.standard_normal(1024)
                out=a.feed(x)
            return out
        loud=feed(15,.3,True)
        quiet=feed(15,.03,False)
        self.assertGreater(loud.arousal,.5)
        self.assertLess(quiet.arousal,.3)

class Phrase(unittest.TestCase):
    def test_reveal(self):
        line='we keep running through the night'
        starts=[0,1,2,3,4,5]
        shown=phrase(line,starts,2,2.05,120,36)
        self.assertEqual([w[0] for w in shown],['WE','KEEP','RUNNING'])
        self.assertTrue(shown[-1][-1])
        self.assertLess(shown[-1][5],.1)
        for w,x,y,sx,sy,age,cur in shown:
            self.assertTrue(0<=x and x+(len(w)*6-1)*sx<=120 and 3<=y and y+7*sy<=36-6)
    def test_layout_fits(self):
        self.assertIsNotNone(layout(('HELLO',),48,17))
        for W,H in [(96,27),(160,45)]:
            self.assertIsNotNone(layout(('HELLO','THERE','FRIEND'),W,H))
    def test_frame_modes(self):
        rows=[(0,'hello there my friend')]
        for big in (0,1,2):
            data=frame(96,27,1.5,10,'A','T',rows,synthetic(1.5),'TEST',big=big)
            self.assertIn('HELLO',ansi(data))
