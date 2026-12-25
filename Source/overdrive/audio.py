"""Causal spectral features. No PCM leaves this process."""
from dataclasses import dataclass
from collections import deque
from math import exp
import numpy as np

@dataclass(frozen=True)
class Features:
    bass: float
    hit: float
    bands: np.ndarray
    energy: float
    bpm: int = 0
    confidence: float = 0.
    mood: str = ''
    section: str = ''
    family: str = ''
    beat: float = 0.
    arousal: float = .5
    valence: float = .5
    key: str = ''

def synthetic(t, drive=.55):
    bpm = int(72 + drive*82)
    phase = t*bpm/60
    beat = exp(-5*(phase%1))
    top = exp(-6*((2*phase)%1))
    bands = (.55+.45*np.cos(np.arange(48)*.35+t*3))*(.42+.58*beat)
    return Features(beat, top, bands, drive, bpm, arousal=drive)

# Krumhansl-Kessler key profiles, C first.
MAJOR = np.array([6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88])
MINOR = np.array([6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17])
NOTES = 'C C# D D# E F F# G G# A A# B'.split()
PROFILES = np.array([np.roll(MAJOR,k) for k in range(12)]+[np.roll(MINOR,k) for k in range(12)])
PROFILES = (PROFILES-PROFILES.mean(axis=1,keepdims=True))
PROFILES /= np.linalg.norm(PROFILES,axis=1,keepdims=True)

def smooth(value,target,dt,tau):
    return value+(target-value)*(1-exp(-dt/tau))

class Analyzer:
    """A rolling 60 ms FFT, per-band peak envelopes and onset autocorrelation."""
    def __init__(self, rate):
        self.rate = rate
        self.n = round(rate*.06)
        self.samples = np.zeros(self.n)
        self.window = np.hanning(self.n)
        self.last = np.zeros(self.n//2+1)
        self.edges = np.geomspace(1,370,49).astype(int)
        self.peaks = np.full(50,.001)
        self.envelope = np.zeros(50)
        self.hist = []
        self.rhythm = []
        self.anchor = -100.
        self.lock = 0.
        self.groove = 0.
        self.lock_time = -100.
        self.energy = self.level = self.since = 0.
        self.bpm = 0
        self.brightness = self.weight = self.baseline = self.elapsed = 0.
        self.confidence = self.interval = 0.
        self.last_onset = -1.
        self.section = ''
        self.hold = 0.
        self.prev_bass = 0.
        self.density = self.average_flux = 0.
        # Online BPM hint (octave unknown). 0 when not available.
        self.prior = 0.
        # Long window for pitch classes: about 170 ms.
        self.long_n = 1<<int(np.ceil(np.log2(rate*.17)))
        self.long = np.zeros(self.long_n)
        self.long_window = np.hanning(self.long_n)
        freqs = np.fft.rfftfreq(self.long_n,1/rate)
        pick = (freqs>105)&(freqs<2100)
        self.pc_bins = np.nonzero(pick)[0]
        self.pc_class = ((np.round(12*np.log2(freqs[pick]/440))+9)%12).astype(int)
        self.chroma = np.zeros(12)
        self.chroma_clock = 0.
        self.mode_score = 0.
        self.key = ''
        # Loudness relative to the loud parts of this song, plus attack density.
        self.loud = self.ref = None
        self.onsets = []
        self.arousal = self.arousal_base = .5
        self.valence = .5
        self.calm_section = 0.
        # Drum evidence: sudden broadband rises. Gates the generated beat pulse.
        self.band_hist = deque(maxlen=9)
        hz = rate/self.n
        edges = np.unique(np.geomspace(150/hz,min(8000,rate*.45)/hz,25).astype(int))
        self.perc_edges = edges[np.r_[True,np.diff(edges)>=2]]
        self.perc_peak = self.drums = self.gate = 0.

    def feed(self, chunk):
        dt = len(chunk)/self.rate
        n = min(len(chunk),self.n)
        self.samples[:-n] = self.samples[n:]
        self.samples[-n:] = chunk[-n:]
        mag = np.abs(np.fft.rfft(self.samples*self.window))*(4/self.n)
        flux = np.maximum(0,mag[15:350]-self.last[15:350]).sum()
        delta_mag = np.maximum(0,mag-self.last)
        self.rhythm.append((delta_mag[2:9].sum(),delta_mag[9:45].sum(),delta_mag[120:380].sum()))
        self.rhythm = self.rhythm[-round(12/dt):]
        self.last = mag
        power = np.r_[0,np.cumsum(mag*mag)]
        bands = np.sqrt(power[self.edges[1:]+1]-power[self.edges[:-1]])
        raw = np.r_[np.linalg.norm(mag[1:10]),flux,bands]
        self.percussion(power,dt)
        self.peaks = np.maximum(.0005,np.maximum(raw,self.peaks*exp(-dt/3.5)))
        self.envelope = np.maximum(raw/self.peaks,self.envelope*exp(-dt/.085))
        rms = float(np.sqrt(np.mean(chunk*chunk)))
        self.level = max(rms,self.level*exp(-dt/7))
        activity = min(1.,.52*rms/max(.001,self.level)+.31*self.envelope[0]+.44*self.envelope[1])
        self.energy += (activity-self.energy)*(1-exp(-dt/.85))
        # Differential bass plus broadband spectral flux isolates attacks.
        self.elapsed += dt
        attack = .62*raw[1]/self.peaks[1]+.38*max(0,raw[0]-self.prev_bass)/self.peaks[0]
        self.prev_bass = raw[0]
        self.average_flux += (attack-self.average_flux)*(1-exp(-dt/.42))
        novelty = max(0,attack-self.average_flux*1.25)
        if novelty>.095 and self.elapsed-self.last_onset>.17:
            self.last_onset = self.elapsed
            self.onsets.append(self.elapsed)
        while self.onsets and self.onsets[0]<self.elapsed-4:
            self.onsets.pop(0)
        self.long[:-n] = self.long[n:]
        self.long[-n:] = chunk[-n:]
        self.hist.append(float(novelty))
        self.hist = self.hist[-round(12/dt):]
        self.since += dt
        if self.since>=.75 and len(self.hist)*dt>=3:
            self.since = 0
            x = np.array(self.hist)-np.mean(self.hist)
            ac = np.correlate(x,x,'full')[len(x)-1:]
            ac /= max(1e-8,ac[0])
            lag = np.arange(round(60/(185*dt)),round(60/(68*dt))+1)
            score = ac[lag]+.38*ac[2*lag]+.18*ac[3*lag]
            if self.interval:
                score += .05*np.exp(-abs(lag*dt-self.interval)*22)
            if self.prior:
                for k,w in ((1,.1),(.5,.06),(2,.06)):
                    score += w*np.exp(-abs(lag*dt-60/(self.prior*k))*30)
            best = int(lag[score.argmax()])
            # A rounded lag can give the octave a stronger score. Test its
            # half-period against the actual onset peak before locking.
            half = round(best/2)
            if half>=lag[0] and ac[half]>.38*ac[best] and ac[half]>.16:
                best = half
            self.confidence = float(np.clip(score.max(),0,1))
            if self.confidence>.11:
                a,b,c = ac[best-1:best+2]
                delta = np.clip(.5*(a-c)/(a-2*b+c+1e-9),-.5,.5)
                refined = best+delta
                for multiple in (2,3):
                    center = round(refined*multiple)
                    j = center-1+int(np.argmax(ac[center-1:center+2]))
                    if ac[j]>.22 and abs(j/multiple-refined)<.65:
                        a,b,c = ac[j-1:j+2]
                        frac = np.clip(.5*(a-c)/(a-2*b+c+1e-9),-.5,.5)
                        refined = (j+frac)/multiple
                self.interval = refined*dt
                self.bpm = round(60/self.interval)
            else:
                self.bpm = 0
            # Compare the same drum timbre across 2 and 4 beats. Contrast
            # against subdivisions keeps a straight 170 BPM click at 170.
            events=np.array(self.rhythm)
            events-=events.mean(axis=0)
            corr=np.zeros(len(events))
            for channel,weight in zip(events.T,(.46,.22,.32)):
                ac=np.correlate(channel,channel,'full')[len(events)-1:]
                corr+=weight*ac/max(1e-8,ac[0])
            if len(events)*dt>=5:
                lags=np.arange(round(.84/dt),round(1.81/dt))
                score=corr[lags]+.47*corr[2*lags]+.15*corr[lags//2]
                if self.lock:
                    score+=.065*np.exp(-abs(lags*dt-2*self.lock)*14)
                if self.prior:
                    for k in (.5,1,2):
                        score+=.05*np.exp(-abs(lags*dt-120/(self.prior*k))*14)
                j=int(lags[score.argmax()])
                def peak(k):
                    return max(corr[round(k)-1:round(k)+2])
                contrast=corr[j]-max(peak(j/4),peak(j/2))
                if self.gate>.3 and self.brightness>.065 and corr[j]>.155 and contrast>.047 and peak(j*2)>.07:
                    sub=2*j-1+int(np.argmax(corr[2*j-1:2*j+2]))
                    step=(j+.5*sub)*dt/4
                    if self.lock and abs(step-self.lock)<.022:
                        step=.65*self.lock+.35*step
                    self.lock=step
                    self.lock_time=self.elapsed
                    self.groove=min(1.,float(corr[j])*2)
                    times=np.arange(len(events))*dt
                    attacks=np.maximum(0,events)/(events.std(axis=0)+1e-7)
                    votes=attacks@np.array([.32,.12,.56])
                    phase=np.sum(votes*np.exp(2j*np.pi*times/step))
                    self.anchor=self.elapsed-times[-1]+np.angle(phase)*step/(2*np.pi)-.025
            if self.lock and self.elapsed-self.lock_time<4:
                self.bpm=round(60/self.lock)
                self.confidence=max(self.groove,self.confidence)
            else:
                self.lock=0
            if self.prior and self.bpm:
                for k in (.5,1,2):
                    if abs(self.bpm-self.prior*k)<self.prior*k*.04:
                        self.bpm=round(self.prior*k)
        alpha = 1-exp(-dt/1.5)
        self.brightness += (mag[115:380].sum()/(mag[1:380].sum()+1e-8)-self.brightness)*alpha
        self.weight += (power[11]/(power[380]+1e-9)-self.weight)*alpha
        self.density += (min(1,novelty*8)-self.density)*alpha
        self.baseline += (self.energy-self.baseline)*(1-exp(-dt/8))
        self.tone(dt,rms)
        self.excitement(dt,rms)
        a,v = self.arousal,self.valence
        mood = (('melancholy' if v<.45 else 'serene') if a<.3 else
                ('fierce' if v<.45 else 'euphoric') if a>.64 else
                'brooding' if v<.4 else 'bright' if v>.6 else 'steady')
        if self.elapsed>6 and self.elapsed>self.hold:
            self.section = 'SURGE' if a>self.arousal_base+.12 else 'BREAK' if a<self.arousal_base-.13 else self.section if self.section and abs(a-self.arousal_base)>.07 else ''
            self.hold = self.elapsed+(2.5 if self.section else .4)
        family = style_vote(self.weight,self.brightness,self.density,self.energy,self.bpm,self.confidence)
        # A tempo estimate can persist through a rest. Let the displayed pulse go quiet.
        if rms<.00008 and max(self.envelope)<.05:
            return Features(0.,0.,np.zeros(48),self.energy,self.bpm,self.confidence,mood,self.section,family,0.,a,v,self.key)
        beat = exp(-12*(self.elapsed-self.last_onset))*self.gate
        soft = .2+.8*self.gate
        if self.lock:
            phase=(self.elapsed-self.anchor)%self.lock
            beat=exp(-10*min(phase,1.8*(self.lock-phase)))
            if self.bpm<108 and self.weight>.18:
                family='hip-hop'
            if self.bpm<108 and mood=='fierce':
                mood='steady'
            beat*=self.gate
            return Features(.48*self.envelope[0]+.52*beat,max(.48*self.envelope[1]*soft,beat),
                            self.envelope[2:],self.energy,self.bpm,self.confidence,mood,self.section,family,beat,a,v,self.key)
        return Features(self.envelope[0],max(self.envelope[1]*soft,beat),self.envelope[2:],
                        self.energy,self.bpm,self.confidence,mood,self.section,family,beat,a,v,self.key)

    def percussion(self,power,dt):
        """How drum-like the last moment was: the share of 150 Hz - 8 kHz bands whose energy jumped
        to at least 3x the recent median. Swells, vocals and sustained chords rise slowly or narrowly."""
        e = self.perc_edges
        bands = power[e[1:]]-power[e[:-1]]
        hit = 0.
        if len(self.band_hist)>=5:
            med = np.median(np.array(self.band_hist),axis=0)
            loud = med>med.max()*1e-4+1e-12
            if loud.sum()>=6:
                hit = float(np.mean(bands[loud]>3*med[loud]))
        self.band_hist.append(bands)
        # Hold a hit for about a beat, then let the drum level follow slowly downward.
        self.perc_peak = max(hit,self.perc_peak*exp(-dt/.6))
        self.drums = smooth(self.drums,self.perc_peak,dt,.35 if self.perc_peak>self.drums else 2.)
        self.gate = float(np.clip((self.drums-.13)/.1,0,1))

    def tone(self,dt,rms):
        """Pitch-class profile over ~10 s and a major/minor estimate."""
        self.chroma_clock += dt
        if self.chroma_clock<.2:
            return
        step,self.chroma_clock = self.chroma_clock,0.
        if rms<.003:
            return
        spec = np.abs(np.fft.rfft(self.long*self.long_window))[self.pc_bins]
        c = np.bincount(self.pc_class,weights=np.sqrt(spec),minlength=12)
        if c.sum()<=0:
            return
        c = c/c.sum()
        self.chroma += (c-self.chroma)*(1-exp(-step/9))
        x = self.chroma-self.chroma.mean()
        norm = np.linalg.norm(x)
        if norm<1e-6:
            return
        corr = PROFILES@(x/norm)
        major,minor = corr[:12].max(),corr[12:].max()
        best = int(corr.argmax())
        if corr[best]>.45:
            self.key = NOTES[best%12]+('' if best<12 else 'm')
        self.mode_score = smooth(self.mode_score,float(np.clip((major-minor)*5,-1,1)),step,6)

    def excitement(self,dt,rms):
        """Arousal: loudness against the loud parts of this song, attack density, brightness and tempo."""
        db = 20*np.log10(rms+1e-9)
        if db>-65:
            if self.loud is None:
                self.loud = self.ref = db
            self.loud = smooth(self.loud,db,dt,.9)
            # Peak-follow quickly, forget slowly (about 2.4 dB per minute).
            self.ref = smooth(self.ref,self.loud,dt,1.5) if self.loud>self.ref else self.ref-.04*dt
        if self.loud is None:
            return
        relative = np.clip(1+(self.loud-self.ref)/10,0,1)
        absolute = np.clip((self.loud+32)/20,0,1)
        busy = np.clip(len(self.onsets)/4/4.5,0,1)
        bright = np.clip((self.brightness-.06)/.3,0,1)
        tempo = np.clip((self.bpm-70)/90,0,1) if self.bpm else .45
        raw = (.32*relative+.13*absolute+.22*busy+.12*bright+.09*tempo+.12*min(1,self.density*3))
        if db<-60:
            raw = 0.
        self.arousal = smooth(self.arousal,raw,dt,2. if raw>self.arousal else 3.5)
        self.arousal_base = smooth(self.arousal_base,self.arousal,dt,25)
        target = .5+.3*self.mode_score+.2*(bright-.45)+.12*(tempo-.45)
        self.valence = smooth(self.valence,float(np.clip(target,0,1)),dt,5)

def style_vote(weight,bright,density,energy,bpm,confidence):
    """Broad musical texture only. Catalog genre, when present, takes priority."""
    bass = min(1,weight*1.6)
    treble = min(1,bright*3)
    busy = min(1,density*3.4)
    fast = max(0,min(1,(bpm-90)/45)) if bpm else .4
    pulse = min(1,confidence*1.8)
    votes = {
        'ambient': 1.6*(1-energy)+.5*(1-busy)+.3*(1-pulse),
        'dance': .75*fast+.75*pulse+.65*bass+.5*energy,
        'hip-hop': .95*bass+.55*(1-fast)+.6*busy+.32*pulse,
        'pop': .76*treble+.55*busy+.56*pulse+.55*energy,
        'rock': .85*treble+.85*energy+.38*busy+.5*(1-bass),
        'soul': .52*(1-fast)+.47*(1-treble)+.65*(1-busy)+.37*energy,
    }
    return max(votes,key=votes.get)
