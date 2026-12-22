"""Eroded alpine heightfield (original, procedural). Saves terrain.npy (N x N, world 24 x 24)."""
import numpy as np, numba as nb
from scipy.ndimage import gaussian_filter, zoom
N=1500; W=24.0
rng=np.random.default_rng(41)
def noise(freq,seed):
    r=np.random.default_rng(seed); g=r.random((freq+4,freq+4))
    z=zoom(g,N/(freq)+0.001,order=3)[:N,:N]; return z*2-1
def ridged(base,octs,seed,gain=.5):
    out=np.zeros((N,N)); amp=1; w=np.ones((N,N)); tot=0
    for o in range(octs):
        n=1-np.abs(noise(int(base*2**o),seed+o)); n=n*n; n*=w; w=np.clip(n*1.6,0,1)
        out+=n*amp; tot+=amp; amp*=gain
    return out/tot
y,x=np.mgrid[0:N,0:N]/N*W; x=x-W/2          # x: left-right, y: away from the camera
warp=noise(5,7)*.9; warp2=noise(5,8)*.9; X=x+warp; Y=y+warp2
def peak(px,py,r,h,p=1.25): 
    d=np.sqrt(((X-px)/r)**2+((Y-py)/(r*.9))**2); return h*np.clip(1-d,0,None)**p
def crest(px,py,r,h,seed,p=1.05):
    """A peak with 5 uneven spurs: sharp summit, concave flanks."""
    q=np.random.default_rng(seed); dx=X-px; dy=(Y-py)/.95; d=np.sqrt(dx*dx+dy*dy)/r; th=np.arctan2(dy,dx)
    k=np.zeros_like(d)
    for j in range(5):
        t0=j*2*np.pi/5+q.uniform(-.45,.45); dd=np.abs(np.angle(np.exp(1j*(th-t0+.55*np.sin(d*5+q.uniform(0,6)))))); k=np.maximum(k,np.exp(-(dd/.34)**1.4)*q.uniform(.75,1.1))
    s_=np.clip(1-d/(.62+.50*k),0,None); return h*(.55*s_**p+.45*s_**2.3)
pk=[crest(3.1,13.6,7.2,5.6,1),crest(7.9,16.5,6.2,3.9,2),crest(-1.6,19,5.6,3.6,3),crest(-7.2,15.6,6.4,4.0,4),crest(-3.9,21,6,4.4,5),
    crest(11.5,12.2,5,2.4,6),crest(-11.8,11.5,5.2,2.6,7),crest(5.4,20,5.4,4.3,8),crest(1.0,15.8,4.2,2.9,9),crest(5.6,12.6,3.6,2.5,10),crest(-9.8,20,5,4.0,11)]
env=np.log(sum(np.exp(6*np.clip(p_,0,9)) for p_ in pk)-len(pk)+1)/6
r=ridged(4,7,20); r2=ridged(9,6,60)
h=env*(.72+.42*r)+.42*(r2-.35)*np.clip(env,0,1.1)-.10
h+=.05*noise(40,3)*np.clip(env,0,1)
h=h.astype(np.float64)
@nb.njit
def erode(h,n,seed):
    np.random.seed(seed); N=h.shape[0]
    for k in range(n):
        px=np.random.random()*(N-3)+1; py=np.random.random()*(N-3)+1
        dx=dy=0.; s=1.; w=1.; sed=0.
        for i in range(70):
            ix=int(px); iy=int(py); fx=px-ix; fy=py-iy
            a=h[iy,ix]; b=h[iy,ix+1]; c=h[iy+1,ix]; d=h[iy+1,ix+1]
            gx=(b-a)*(1-fy)+(d-c)*fy; gy=(c-a)*(1-fx)+(d-b)*fx
            H=a*(1-fx)*(1-fy)+b*fx*(1-fy)+c*(1-fx)*fy+d*fx*fy
            dx=dx*.25-gx*.75; dy=dy*.25-gy*.75; L=(dx*dx+dy*dy)**.5
            if L<1e-9: break
            dx/=L; dy/=L; nx=px+dx; ny=py+dy
            if nx<1 or ny<1 or nx>=N-2 or ny>=N-2: break
            jx=int(nx); jy=int(ny); gx2=nx-jx; gy2=ny-jy
            H2=h[jy,jx]*(1-gx2)*(1-gy2)+h[jy,jx+1]*gx2*(1-gy2)+h[jy+1,jx]*(1-gx2)*gy2+h[jy+1,jx+1]*gx2*gy2
            dh=H2-H; cap=max(-dh,.0006)*s*w*5.
            if sed>cap or dh>0:
                dep=min(dh,sed) if dh>0 else (sed-cap)*.25
                sed-=dep
                h[iy,ix]+=dep*(1-fx)*(1-fy); h[iy,ix+1]+=dep*fx*(1-fy); h[iy+1,ix]+=dep*(1-fx)*fy; h[iy+1,ix+1]+=dep*fx*fy
            else:
                er=min((cap-sed)*.28,-dh); sed+=er
                for ox in range(-1,3):
                    for oy in range(-1,3):
                        qx=ix+ox; qy=iy+oy
                        if 0<=qx<N and 0<=qy<N:
                            h[qy,qx]-=er*(.14 if (ox in (0,1) and oy in (0,1)) else .0367)
            s=min((max(s*s-dh*3,0.01))**.5,3.); w*=.985; px=nx; py=ny
    return h
h=erode(h,900000,5)
h=.85*h+.15*gaussian_filter(h,1.2)
np.save("terrain.npy",h.astype(np.float32)); print(h.min(),h.max())
