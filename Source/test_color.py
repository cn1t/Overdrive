import unittest
import numpy as np
from overdrive.art import tint,tones
from overdrive.stage import PALETTES,trace

class CoverColor(unittest.TestCase):
    def test_population(self):
        pixels=np.array([[30,50,190]]*200+[[218,72,48]]*100+[[255,0,0]])
        self.assertEqual(tones(pixels),[(30,50,190)])
    def test_mood(self):
        base=PALETTES[0]
        inks=[(255,60,10)]
        hot=tint(base,inks,0,.62)
        soft=tint(base,inks,1,.62)
        self.assertTrue(all(r==g==b for r,g,b in hot[5:7]))
        self.assertEqual(hot,tint(PALETTES[5],inks,0,.62))
        self.assertTrue(all(r>=g>=b for r,g,b in hot))
        diff=lambda row:max(row[7])-min(row[7])
        self.assertGreater(diff(hot),diff(soft))
        self.assertEqual(tint(base,[],1,.5),base)
    def test_small_accent(self):
        for c in [(250,8,7),(8,250,7),(7,8,250)]:
            pixels=np.array([[238,238,238]]*850+[[178,205,216]]*120+[c]*30)
            self.assertEqual(tones(pixels),[c])
        gray=tint(PALETTES[1],tones(np.full((80,160,3),64)),1,.8)
        self.assertTrue(all(r==g==b for r,g,b in gray))
    def test_trace(self):
        def draw(b,h,f):
            a=np.full((32,115),32)
            trace(a,1,b,h,f)
            return a
        silent=draw(0,0,np.zeros(48))
        self.assertEqual(np.count_nonzero(silent!=32),115)
        self.assertEqual(np.unique(np.where(silent!=32)[0]).size,1)
        for args in [(1,0,np.zeros(48)),(0,1,np.zeros(48)),(0,0,np.ones(48))]:
            a=draw(*args)
            self.assertTrue((a[:2]==32).all() and (a[-5:]==32).all())
            self.assertGreater(np.unique(np.where(a!=32)[0]).size,3)
