"""Chooses palette, scene, intensity and speed from the music. One Director per song.

Three tiers:
  tame  - quiet, sparse or slow passages: light palettes (Mist, Jade), gentle scenes, slower motion
  flow  - the song's own genre look
  drive - loud, dense choruses and drops: hot palettes, aggressive scenes, faster motion
Tier changes are debounced and held so the stage does not flicker between looks.
"""
import zlib
from dataclasses import dataclass
from .meta import FAMILIES

TAME_SCENES = (1,7,10,8,5)       # Tide, Orbit, Dunes, Bloom, Horizon
DRIVE_SCENES = (2,9,6,0,3,4)     # Split, Tunnel, Rain, Helix, Corona, Prism
HOLD = dict(tame=18.,flow=13.,drive=9.)
SPEED = dict(tame=.62,flow=.9,drive=1.12)
TIERS = ('tame','flow','drive')

@dataclass(frozen=True)
class Look:
    palette: int
    scene: int
    intensity: float
    speed: float
    tier: str
    arousal: float
    clock: float

class Director:
    def __init__(self,seed=0):
        self.seed = seed
        self.tier = None
        self.pending = None
        self.tier_at = self.scene_at = self.palette_at = -99.
        self.scene = self.palette = None
        self.count = 0
        self.last_t = None
        self.last_line = None
        self.level = None
        self.clock = 0.
        self.speed = self.intensity = None

    def _pick(self,choices):
        self.count += 1
        options = [c for c in choices if c!=self.scene] or list(choices)
        return options[zlib.crc32(f'{self.seed}:{self.count}'.encode())%len(options)]

    def _palette(self,tier,family,valence):
        fam = FAMILIES.get(family,FAMILIES[''])
        if tier=='tame':
            if family=='folk' and valence>.5:
                return 2
            return 1 if valence<.5 or family in ('ambient','classical','indie') else 3
        if tier=='drive':
            if family=='electronic':
                return 5
            if family in ('pop','latin') and valence>=.42:
                return 4
            if family in ('rock','metal','hip-hop') or valence<.5:
                return 0
            return 4
        if fam['palette']>=0:
            return fam['palette']
        return 5 if valence<.4 else 4 if valence>.62 else 2

    def step(self,t,features,family='',live=True,line='',hook=False):
        fam = FAMILIES.get(family,FAMILIES[''])
        # Without measured audio lean on the genre; with it, mostly trust the ears.
        measured = features.arousal if live else fam['prior']
        a = (.8*measured+.2*fam['prior']) if live else measured
        if hook and live:
            a = min(1,a+.05)
        jump = self.last_t is None or t<self.last_t-.5 or t>self.last_t+3
        dt = 0 if jump else max(0,t-self.last_t)
        self.last_t = t
        self.level = a if self.level is None or jump else self.level+(a-self.level)*min(1,dt/1.2)
        a = self.level
        b = fam['bias']
        if self.tier is None or jump:
            want = 'tame' if a<.38+b else 'drive' if a>.65+b else 'flow'
        else:
            # Hysteresis: easier to stay than to enter.
            want = self.tier
            if self.tier=='tame' and a>.47+b:
                want = 'drive' if a>.67+b else 'flow'
            elif self.tier=='drive' and a<.55+b:
                want = 'tame' if a<.36+b else 'flow'
            elif self.tier=='flow':
                if a<.36+b:
                    want = 'tame'
                elif a>.65+b:
                    want = 'drive'
            if features.section=='BREAK' and self.tier=='drive':
                want = 'flow' if a>.4+b else 'tame'
            if features.section=='SURGE' and self.tier=='tame' and a>.42+b:
                want = 'flow'
        change = False
        if self.tier is None or jump:
            self.tier,self.tier_at,self.pending,change = want,t,None,True
        elif want!=self.tier:
            if not self.pending or self.pending[0]!=want:
                self.pending = (want,t)
            settle = .6 if features.section else 1.6
            if t-self.pending[1]>=settle and t-self.tier_at>=4:
                self.tier,self.tier_at,self.pending,change = want,t,None,True
        else:
            self.pending = None
        new_line = line!=self.last_line
        self.last_line = line
        valence = features.valence
        if change or self.palette is None:
            self.palette,self.palette_at = self._palette(self.tier,family,valence),t
        elif t-self.palette_at>20:
            # Valence drifts slowly; let the palette follow at phrase pace.
            target = self._palette(self.tier,family,valence)
            if target!=self.palette and (new_line or not line):
                self.palette,self.palette_at = target,t
        choices = TAME_SCENES if self.tier=='tame' else DRIVE_SCENES if self.tier=='drive' else fam['scenes']
        due = t-self.scene_at>=HOLD[self.tier]
        if change or self.scene is None or (due and (new_line and line or features.beat>.85 or not line and t-self.scene_at>HOLD[self.tier]*1.4)):
            self.scene,self.scene_at = self._pick(choices),t
        intensity = max(.45,min(1.2,.5+.7*a))*(.85 if self.tier=='tame' else 1)
        speed = SPEED[self.tier]
        if live and features.bpm:
            speed *= max(.82,min(1.18,features.bpm/118))
        # Ease speed and intensity, and integrate a visual clock so speed changes never jump the scene.
        if self.speed is None or jump:
            self.speed,self.intensity = speed,intensity
            self.clock = t*speed
        else:
            k = min(1,dt/1.5)
            self.speed += (speed-self.speed)*k
            self.intensity += (intensity-self.intensity)*k
            self.clock += dt*self.speed
        return Look(self.palette,self.scene,round(self.intensity,3),round(self.speed,3),self.tier,a,self.clock)
