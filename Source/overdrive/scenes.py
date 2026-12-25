"""Backgrounds use a 96 x 40 virtual plane. Encoded cells match stage.py."""
import numpy as np
from math import sin,cos,floor,pi

EFFECTS = ['Auto','Echo','Comets','Sparks','Off']
PAIR = [1,2,3,1,3,2,3,2,1,3,2]
DEMO = [(5,5),(6,3),(7,1),(8,4),(9,0),(10,2)]

def field(mode,x,y,r,a,v,bass,hit,bands):
    h,w=x.shape
    out=np.full(x.shape,32,dtype=int)
    stars=((np.arange(w)*37+np.arange(h)[:,None]*67+np.arange(w)*np.arange(h)[:,None]*11)%89<2)
    if mode==5: # Scrolling vanishing point and striped sun
        out[stars]=302
        sun=np.hypot(x,y+7)<11+1.6*bass
        out[sun & (y<2)]=np.where(y[sun & (y<2)]<-8,555,445)
        out[sun & (y>-10) & ((np.arange(h)[:,None]%3)==0)]=32
        ridge=1-abs(x)*.13+1.5*np.sin(x*.27+v)+np.cos(x*.65-v*.7)
        out[(y>ridge)&(y<2)]=222
        out[abs(y-ridge)<.8]=431
        z=32/np.maximum(.5,y-1)
        out[(y>=2)&(abs(np.sin(x*z*.117))<.16)]=303
        out[(y>=2)&((z+v*1.7)%1<.21)]=445
        out[abs(y-2)<1]=573
    elif mode==6: # Independent lanes of falling symbols
        col=np.arange(w)
        step=np.floor(v*(3+col*13%9)+col*17.3).astype(int)
        trail=(step-np.arange(h)[:,None])%(h+7)
        lanes=(col%3!=1)
        limit=4+np.floor(9*bands[col*48//w]).astype(int)
        chars=np.array([48,49,58,47,43,124,46,61])[(col*17+np.arange(h)[:,None]*7+step//3)%8]
        keep=lanes & (trail<limit)
        out[keep]=(chars+128*np.where(trail<3,4,np.where(trail<6,2,1)))[keep]
        out[(trail==0)&lanes]=938 if hit>.55 else 555
    elif mode==7: # Three precessing elliptical paths
        out[stars]=302
        for arm in range(3):
            angle=v*.24+arm*pi/3
            u=x*cos(angle)+y*sin(angle)
            z=y*cos(angle)-x*sin(angle)
            theta=v*(1.1+.17*arm)+arm*2.1
            major=28+bass*3+arm*2
            d=abs(np.hypot(u/major,z/8)-1)
            out[d<.095]=[314,427,559][arm]
            dist=np.hypot(u-major*cos(theta),z-8*sin(theta))
            out[dist<3.6+hit]=427
            out[dist<1.8+hit]=960
    elif mode==8: # Nested petals
        for j in range(3):
            petal=8+6*j+(3+j+bass*2)*np.cos(6*a+v*(1 if j!=1 else -1)+j)
            d=abs(r-petal)
            out[d<2.8]=174
            out[d<1.45]=[314,427,547][j]
            out[d<.56]=[555,445,938][j]
    elif mode==9: # Rolling square tunnel
        turn=.32*sin(v*.65)
        u=x*cos(turn)+y*sin(turn)
        z=y*cos(turn)-x*sin(turn)
        box=np.maximum(abs(u)*.61,abs(z))
        depth=np.log1p(box)*3.3-v*2.8-bass*.32
        edge=depth%1
        out[edge<.37]=174
        out[edge<.18]=np.where((abs(u)*.61>abs(z))[edge<.18],380,445)
        out[abs(abs(u)*.61-abs(z))<1.05]=555
        out[(edge<.2)&(np.floor(depth)%4==0)]=938
    else: # Layered spectrum landscape
        out[stars]=302
        heights=bands[np.arange(w)*48//w]
        for j in range(8):
            ridge=-12+3.9*j+3.8*np.sin(x*.093+v*.74+j*.72)+2.5*np.cos(x*.17-v*.49+j*.67)
            ridge+=1.3*np.sin(x*.33+v+j)-heights*(1+bass*2)
            out[y>ridge]=32
            out[(y>ridge)&(y<ridge+2.6)]=174
            out[abs(y-ridge)<.86]=[302,314,430,446,427,573,555,938][j]
    return out

def accents(canvas,t,bass,hit,effect,R):
    h,w=canvas.shape
    # Side rails kick inward at the attack and recede with the bass.
    if effect!=4 and hit>.4:
        size=max(1,int((h-7)*.4*min(1,hit)))
        mid=(h-4)//2
        for j in range(size):
            inset=int((size-j)*min(1,bass)*.55)
            for y in (mid+j,mid-j):
                if 2<=y<h-5:
                    canvas[y,inset]=canvas[y,w-1-inset]=555 if j%3 else 938
    if effect==1:
        ripple=(t*.54)%1
        d=abs(R-(3+44*ripple+bass*1.8))
        canvas[d<.75]=427 if ripple>.64 else 938
        canvas[abs(d-2.7)<.46]=302
    elif effect==2:
        for i in range(9):
            u=(i*.382+t*(.21+.047*(i%3)))%1
            for n in range(5+floor(hit*4)):
                x=floor(w*(1.12-1.24*u))+n
                y=floor(h*((i*.731+u*.64)%1))-n//2
                if 0<=x<w and 2<=y<h-5:
                    canvas[y,x]=938 if n==0 else 431 if n<4 else 174
    elif effect==3:
        for i in range(52):
            u=(i*.618+t*.75)%1
            a=i*2.399+t*.19
            r=.055+u*u*.54+hit*.065
            x=floor(w*(.5+r*cos(a)))
            y=floor((h-4)*.5+(h-7)*r*sin(a))
            if 0<=x<w and 2<=y<h-5:
                canvas[y,x]=938 if hit>.42 and i%3==0 else 555 if u<.7 else 302
