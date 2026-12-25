"""Renderer and audio cost only. No terminal or audio hardware needed."""
import time
import numpy as np
from overdrive.audio import Analyzer
from overdrive.stage import frame,ansi
from overdrive.app import DEMO

for w,h in ((96,27),(128,36),(180,50)):
    analyzer=Analyzer(48000)
    samples=np.random.default_rng(42).standard_normal((600,1024))*.1
    timings=[]
    for i in range(300):
        start=time.perf_counter()
        analyzer.feed(samples[i*2])
        f=analyzer.feed(samples[i*2+1])
        data=frame(w,h,i/16,20,'Overdrive','Test',DEMO,f,'LIVE',scene=i%11,style=i%6)
        payload=ansi(data).encode('utf-8')
        timings.append(1000*(time.perf_counter()-start))
    print(f'{w}x{h} median / p95 / p99 ms',np.round(np.percentile(timings,[50,95,99]),2))
