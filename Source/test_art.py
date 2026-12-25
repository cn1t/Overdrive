import unittest
import numpy as np
from overdrive.art import analyze, Layers
from overdrive.stage import PALETTES

class TestArt(unittest.TestCase):
    def test_art_and_fade(self):
        stack=Layers()
        stack.art=analyze(np.random.default_rng(1).integers(0,255,(80,160,3),dtype=np.uint8))[0]
        def step(t,inst,mode=1):
            cells=np.full((30,100),32)
            stack.time=t
            stack.apply(cells,mode,mode,.3,inst)
            return cells,stack.palette(PALETTES[mode])
        start,_=step(0,False)
        self.assertTrue((start==32).all())
        step(.1,True,2)
        mid,color=step(.25,True,2)
        self.assertNotEqual(color,PALETTES[2])
        step(.8,True,2)
        end,color=step(1,True,2)
        self.assertEqual(color,PALETTES[2])
        self.assertTrue((end!=32).any())
        self.assertFalse(np.array_equal(mid,end))
        self.assertTrue((step(1,False)[0]==32).all())
        stack.enabled=False
        self.assertTrue((step(4,True)[0]==32).all())

    def test_short_gaps(self):
        from overdrive.stage import long_break
        rows=[(1,'one'),(2,''),(3,'two'),(4,''),(5,''),(7,'three')]
        for t in (0,2,2.95,13.2):
            self.assertFalse(long_break(rows,t,14))
        for t in (4,5,6.99):
            self.assertTrue(long_break(rows,t,14))
        self.assertTrue(long_break([],0,2))

    def test_no_old_cells(self):
        stack=Layers()
        for i in range(20):
            cells=np.full((30,100),65+i)
            stack.time=i*.04
            stack.apply(cells,1,i%3,.3,False)
            stack.palette(PALETTES[i%3])
            self.assertTrue((cells==65+i).all())

    def test_spotify_footer(self):
        from PIL import Image,ImageDraw
        from overdrive.art import spotify_cover
        im=Image.new('RGB',(100,100),'black')
        draw=ImageDraw.Draw(im)
        draw.rectangle((11,0,88,77),fill='red')
        draw.ellipse((18,82,35,99),fill='white')
        for x in range(40,81,6):
            draw.rectangle((x,86,x+2,95),fill='white')
        cover=spotify_cover(im)
        self.assertEqual(cover.size,(78,78))
        self.assertEqual(cover.getcolors(),[(78*78,(255,0,0))])
        self.assertIs(spotify_cover(cover),cover)
        plain=Image.new("RGB",(200,200),"black")
        self.assertIs(spotify_cover(plain),plain)
