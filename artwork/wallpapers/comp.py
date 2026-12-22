"""Composite: sky, clouds, light arc, mist by height+distance, lake reflection, trees. Mono or dusk."""
import numpy as np, OpenEXR, sys
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter, zoom, map_coordinates, gaussian_filter1d
mode=sys.argv[1]; out=sys.argv[2]
rd=lambda p:list(OpenEXR.File(p).channels().values())[0].pixels
C=rd("mt_c.exr").astype(np.float32); P=rd("mt_p.exr")[...,:3].astype(np.float32)
H,W=C.shape[:2]; a=C[...,3:4]; a=np.clip(a,0,1)
# camera: height .42, shift .10 -> horizon row
hz=int(H/2+.10*W)-1
def noise(fx,fy,seed,octs=5):
    r=np.random.default_rng(seed); o=np.zeros((H,W),np.float32); amp=1
    for k in range(octs):
        g=r.random((int(fy*2**k)+4,int(fx*2**k)+4)).astype(np.float32)
        yy=np.linspace(1,g.shape[0]-3,H); xx=np.linspace(1,g.shape[1]-3,W)
        o+=amp*map_coordinates(g,np.meshgrid(yy,xx,indexing="ij"),order=3); amp*=.5
    o-=o.min(); return o/o.max()
Y,X=np.mgrid[0:H,0:W].astype(np.float32); u=X/W; v=Y/hz
mono=mode=="mono"
def ramp(t,stops):
    t=np.clip(t,0,1); xs=[s[0] for s in stops]
    return np.stack([np.interp(t,xs,[s[1][i] for s in stops]) for i in range(3)],-1).astype(np.float32)
hexc=lambda h:tuple((int(h[i:i+2],16)/255)**2.2 for i in (0,2,4))
if mono: sky=ramp(v,[(0,hexc("1b1c1f")),(.35,hexc("3c3e42")),(.7,hexc("8a8d92")),(1,hexc("d3d5d8"))]); fogc=np.array(hexc("cfd2d6")); glow=np.array(hexc("f4f5f7")); tint=np.array([1,1,1.])
else: sky=ramp(v,[(0,hexc("1d2350")),(.32,hexc("5a4a9c")),(.6,hexc("d9748c")),(.82,hexc("ffab73")),(1,hexc("ffdca4"))]); fogc=np.array(hexc("ffc2a0")); glow=np.array(hexc("fff0c8")); tint=np.array([1.08,.86,.98])
# sun disc glow + thin arc, sitting behind the main peak
cx,cy,R=.60*W,.47*hz+.16*H,.285*H*1.12
d=np.sqrt((X-cx)**2+(Y-cy)**2)
g=np.exp(-(d/(.55*H))**2)*.55
sky=sky*(1-g[...,None]*.6)+glow*g[...,None]*.75
cl=noise(5,4,3,6); cl=np.clip((cl-.48)*2.6,0,1)*np.clip(v*1.5-.1,0,1)*(.9 if mono else .6); lit=gaussian_filter(cl,6); gy,gx=np.gradient(lit); shade=np.clip(.80-gx*42*W/2560-gy*20*W/2560,.35,1.25)
sky=sky*(1-cl[...,None]*.55)+(fogc*shade[...,None])*cl[...,None]*.55
ang=np.arctan2(cy-Y,X-cx); w=np.clip(np.cos((ang-.62)/1.55),0,1)**2.2
ring=np.exp(-((d-R)/(.0011*H))**2)*w; halo=np.exp(-np.abs(d-R)/(.018*H))*w*.32; inner=np.where(d<R,1,0)*np.clip(1-(R-d)/(R*.8),0,1)*w*.10
arc=(ring*1.0+halo+inner)[...,None]*(glow*1.15)
sky=sky+arc
# terrain
T=C[...,:3]/np.maximum(a,1e-4)
if mono: L=T@np.array([.3,.59,.11],np.float32); L=np.clip(L,0,None); L=L**1.18*1.22; T=np.repeat(L[...,None],3,-1)
else: T=T*tint; sh=np.clip(T.mean(-1,keepdims=True),0,1); T=T*(1-.35*(1-sh))+np.array(hexc("4a3a7a"))*.16*(1-sh)
dist=np.where(a[...,0]>.5,P[...,1]+3.2,60); z=P[...,2]
n=noise(6,14,11,6); n2=noise(3,9,12,5)
def fog(dist,z,n):
    top=.22+1.75*np.clip(n-.40,0,1)+.035*np.clip(dist-9,0,20)
    low=np.clip((top-z)/.62,0,1)**1.25*np.clip((dist-5.5)/7,0,1)
    air=1-np.exp(-np.clip(dist-6,0,None)*(.030 if mono else .038))
    return 1-(1-low*.93)*(1-air)
f=fog(dist,z,n)[...,None]
fc=fogc*(.70+.42*n2[...,None])
T=T*(1-f)+fc*f
img=sky*(1-a)+T*a
# drifting mist bank just over the far shore
band=np.exp(-((Y-(hz-.012*H))/(.030*H))**2)*np.clip(noise(4,10,31,6)*1.9-.50,0,1)*.85
img=img*(1-band[...,None])+fogc*1.0*band[...,None]
# forest silhouettes: far bank left/right, tall foreground left
def spruce(dr,x,base,h,rng,col):
    dr.polygon([(x-h*.007,base),(x+h*.007,base),(x+.6,base-h*1.0),(x-.6,base-h*1.0)],fill=col)
    k=int(max(9,h/9)); 
    for i in range(k):
        t=i/k; yy=base-h*(1-t)**1.0*.97+0; half=h*.185*(t**.9)+h*.006
        for s in (-1,1):
            q=half*rng.uniform(.65,1.12); dy=q*rng.uniform(.28,.5); th=h/k*rng.uniform(.8,1.35)
            dr.polygon([(x,yy-th*.45),(x+s*q,yy+dy),(x+s*q*.55,yy+dy*.75+th*.12),(x,yy+th*.75)],fill=col)
def forest(xs,basef,hf,seed,soft):
    m=Image.new("L",(W,H),0); dr=ImageDraw.Draw(m); rng=np.random.default_rng(seed)
    for x in xs: dr_x=x*W; spruce(dr,dr_x,basef(x,rng)*H,hf(x,rng)*H,rng,255)
    return np.asarray(m.filter(ImageFilter.GaussianBlur(soft)),np.float32)/255
rng=np.random.default_rng(4); hy=hz/H
land=lambda f:np.clip((Y/H-f)/.002,0,1)
far=np.concatenate([-.02+.40*rng.random(210)**1.5,1.02-.36*rng.random(190)**1.5])
def shore(x): return hy+.004-.050*np.clip((.31-x)/.31,0,1)**1.2-.060*np.clip((x-.73)/.27,0,1)**1.2
F=forest(far,lambda x,r:shore(x)+r.uniform(0,.012),lambda x,r:r.uniform(.016,.046)*np.clip((abs(x-.5)-.09)/.22,.12,1.25),5,.7)
xs=np.arange(W)/W; sh=shore(xs); bank=((Y/H>sh[None,:])&(Y<=hz+2)&((u<.330)|(u>.71))).astype(np.float32); F=np.maximum(F,gaussian_filter(bank,.8)); F[hz+2:]=0; F*=np.clip(np.abs(u-.52)/.10-1.0,0,1)
dark=np.array(hexc("17181a" if mono else "2b1f45")); fm=np.clip((Y-(hz-.085*H))/(.085*H),0,1)[...,None]; tc=dark*(1-.45*fm)+fogc*.45*fm
img=img*(1-F[...,None])+tc*F[...,None]
b2=np.exp(-((Y-(hz+.001*H))/(.010*H))**2)*np.clip(noise(5,6,44,5)*1.8-.35,0,1)*.65
img=img*(1-b2[...,None])+fogc*b2[...,None]
# lake = mirrored picture with ripples
n_l=H-hz; yy=np.arange(n_l); src=hz-1-np.minimum(yy*1.0,hz-1)
rip=noise(18,240,9,3)[hz:]-.5; rip2=noise(5,60,19,3)[hz:]-.5; dep=(yy/n_l)[:,None]
sx=X[hz:]+rip*W*.010*(.15+dep*1.6); sy=src[:,None]+rip*H*.030*(.1+dep*1.8)+rip2*H*.02*dep
R_=np.stack([map_coordinates(img[...,k],[np.clip(sy,0,hz-1),np.clip(sx,0,W-1)],order=1) for k in range(3)],-1)
for k in range(3): R_[...,k]=gaussian_filter1d(R_[...,k],2.2,axis=0)
R_*=(.74-.40*dep[...,None]); sheen=np.clip(noise(3,40,29,4)[hz:]-.55,0,1)[...,None]*.35*(1-dep[...,None]); R_=R_+fogc*sheen
img[hz:]=R_
line=np.exp(-((Y-hz)/2.2)**2)[...,None]*.35; img=img*(1-line)+fogc*line
# foreground: tall spruces and a dark bank on the left
fx=np.array([.012,.040,.075,.118,.150,.193,-.012,.975,1.01,.945]); 
def fb(x,r): return 1.02
G=forest(fx,fb,lambda x,r:(.50*np.exp(-((x-.03)/.09)**2)+.16 if x<.5 else .27+.05*r.random())*r.uniform(.85,1.1),12,1.1)
curve=1-.075*np.clip((.30-xs)/.30,0,1)**1.4-.05*np.clip((xs-.86)/.14,0,1)**1.5+.012*np.interp(np.arange(W),np.linspace(0,W,60),rng.random(60))
G=np.maximum(G,gaussian_filter((Y/H>curve[None,:]).astype(np.float32),1.2))
fcol=np.array(hexc("0b0c0d" if mono else "150f27"))
img=img*(1-G[...,None])+fcol*G[...,None]
vig=1-.30*np.clip(((u-.5)**2*1.5+(Y/H-.5)**2*1.3)*2,0,1); img*=vig[...,None]
o=np.clip(img,0,None); o=o/(1+.10*o); o=np.clip(o,0,1)**(1/2.2)
o+=np.random.default_rng(1).normal(0,.0045,(H,W,1))
Image.fromarray((np.clip(o,0,1)*255).astype(np.uint8)).save(out,quality=93)
