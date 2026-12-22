import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
W,H=2560,1440; r=np.random.default_rng(9); Y,X=np.mgrid[0:H,0:W].astype(np.float32)
cx,cy,R=W*.5,H*2.05,H*1.36; d=np.sqrt((X-cx)**2+(Y-cy)**2); h=(d-R)/H; an=np.arctan2(X-cx,cy-Y)
w=np.exp(-((an-.10)/.30)**2)
img=np.zeros((H,W),np.float32)+.0035
s=np.zeros((H,W),np.float32); n=2600; s[r.integers(0,H,n),r.integers(0,W,n)]=r.random(n)**6*3.2; s=gaussian_filter(s,.8)*2.6+gaussian_filter(np.where(s>1.6,s,0),3)*3
neb=np.zeros((H,W),np.float32)
for k,(q,a) in enumerate(((260,1),(120,.6),(50,.3),(20,.14))): t=gaussian_filter(r.random((H//4,W//4)).astype(np.float32),q/4); t=(t-t.min())/(t.max()-t.min()); neb+=a*np.kron(t,np.ones((4,4),np.float32))[:H,:W]
neb=np.clip(neb/2.04-.42,0,1)*np.exp(-((Y/H-.25+.35*(X/W-.5))/.26)**2)
img+=s*np.clip(h*14,0,1)+gaussian_filter(neb,5)*.09
out=np.clip(h,0,None); img+=np.where(h>=0,(np.exp(-out/.0016)*1.5+np.exp(-out/.011)*.42+np.exp(-out/.07)*.13+np.exp(-out/.30)*.035)*(.10+w),0)
inn=np.clip(-h,0,None); img=np.where(h<0,.0022+(np.exp(-inn/.006)*.55+np.exp(-inn/.035)*.10)*(w**1.4+.02),img)
o=np.clip(img,0,1)**(1/2.2)+r.normal(0,.004,(H,W)); Image.fromarray((np.clip(o,0,1)*255).astype(np.uint8)).convert("RGB").save("eclipse.jpg",quality=93)
