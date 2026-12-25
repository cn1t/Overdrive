import unittest
from overdrive.audio import Analyzer
import numpy as np

class TempoTests(unittest.TestCase):
    def test_tempo(self):
        for target in (78,85,95,102,120,128,145,154,170):
            t=np.arange(48000*15)/48000
            samples=np.sin(2*np.pi*t*85)*np.exp(-45*(t%(60/target)))
            analyzer=Analyzer(48000)
            for i in range(0,len(samples)-1024,1024):
                features=analyzer.feed(samples[i:i+1024])
            self.assertLessEqual(abs(features.bpm-target),2)

class DrumGate(unittest.TestCase):
    """A drumless intro with rhythmic vocal swells must not get a generated beat pulse."""
    def song(self,drums):
        R=48000
        rng=np.random.default_rng(0)
        t=np.arange(R*16)/R
        chord=sum(np.sin(2*np.pi*f*t+k)*(.5**k) for k,f in enumerate([220,277,330,440,554]))*.05
        swell=.6+.4*np.clip(np.sin(2*np.pi*t/.75),0,1)**2
        voice=sum(np.sin(k*2*np.pi*np.cumsum(196+4*np.sin(2*np.pi*5*t))/R)/k for k in range(1,7))*.08*swell
        x=chord+voice
        if drums:
            x=x+.35*np.exp(-28*(t%.75))*np.sin(2*np.pi*55*t)+.12*np.exp(-30*((t+.375)%1.5))*rng.standard_normal(len(t))
            x=x+.05*np.exp(-60*(t%.1875))*rng.standard_normal(len(t))
        a=Analyzer(R)
        beats=[]
        for i in range(0,len(x)-1024,1024):
            f=a.feed(x[i:i+1024])
            if i>R*6:
                beats.append(f.beat)
        return np.percentile(beats,90)
    def test_gate(self):
        self.assertLess(self.song(False),.15)
        self.assertGreater(self.song(True),.4)
