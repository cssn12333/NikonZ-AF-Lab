"""Relative blur evidence from two crops of a stationary scene.

The conditioning image must be a genuinely sharp view of the same material.
Only blur *shape* is scored. No sign, depth or physical cause is identified.
"""
from __future__ import annotations
import math
from functools import lru_cache
from dataclasses import dataclass
import numpy as np
from .tri_read import cv2
from .tri_optics import motion_kernel,disc_kernel

SIZE=68
SIDE=32
SEARCH=8


def crop(p,n):
    h,w=p.shape
    if min(h,w)<n:raise ValueError('Small patch')
    i,j=(h-n)//2,(w-n)//2
    return p[i:i+n,j:j+n]


def check(p):
    if p.ndim!=2 or p.shape!=(SIZE,SIZE) or p.dtype!=np.uint8:
        raise ValueError('Expected 68 by 68 uint8 gray samples')
    return p.astype(np.float32)


def curve(a,b,c):
    denom=a-2*b+c
    if denom>=-1e-8:return 0.
    return min(.5,max(-.5,.5*(a-c)/denom))


def align(p,q):
    """One shared translation estimate, prior to comparing blur hypotheses."""
    a=cv2.GaussianBlur(p,(0,0),1.1)
    b=cv2.GaussianBlur(q,(0,0),.8)
    s=cv2.matchTemplate(crop(b,SIDE+2*SEARCH),crop(a,SIDE),cv2.TM_CCOEFF_NORMED)
    _,v,_,idx=cv2.minMaxLoc(s)
    x,y=idx
    if min(x,y)==0 or max(x,y)>=2*SEARCH or v<.60:return None
    dx=curve(*map(float,s[y,x-1:x+2]))
    dy=curve(*map(float,s[y-1:y+2,x]))
    return x-SEARCH+dx,y-SEARCH+dy


@lru_cache(maxsize=1)
def kernels():
    out=[('none','base',np.ones((1,1),np.float32))]
    for r in (1.5,2.5,3.5):
        out.append(('round',f'disc{r}',disc_kernel(r)))
    for sigma in (.85,1.25,1.8):
        k=cv2.getGaussianKernel(13,sigma,cv2.CV_32F)
        out.append(('round',f'sigma{sigma}',k@k.T))
    for length in (3.,5.,7.):
        for a in range(0,180,15):
            out.append(('line',f'l{length}:{a}',motion_kernel(length,math.radians(a))))
    return tuple(out)


@dataclass(frozen=True)
class Readout:
    shape:str
    kernel:str
    dx:float|None
    dy:float|None
    fit:float|None
    improvement:float|None
    margin:float|None
    reason:str


def residuals(candidate,target):
    """Variance left after an affine photometric fit with positive contrast."""
    a=candidate-candidate.mean(axis=1,keepdims=True)
    b=target-target.mean()
    bnorm=float(np.dot(b,b))
    anorm=np.sum(a*a,axis=1)
    cov=np.sum(a*b,axis=1)
    corr2=np.clip(np.maximum(cov,0)**2/np.maximum(anorm*bnorm,1.e-12),0,1)
    gain=cov/np.maximum(anorm,1.e-12)
    return 1-corr2,gain


def read(ref,obs):
    """Report intact, round-like, line-like or unknown. The shape has no units."""
    a,b=check(ref),check(obs)
    def abstain(why):return Readout('unknown','',None,None,None,None,None,why)
    if np.std(crop(a,SIDE))<5 or np.std(crop(b,SIDE))<3:
        return abstain('texture')
    pair=align(a,b)
    if pair is None:return abstain('translation')
    dx,dy=pair
    # Model on the actual sampling grid. Avoid additional smoothing of the query.
    tx,ty=round(dx),round(dy)
    mat=np.float32([[1,0,dx-tx],[0,1,dy-ty]])
    p=cv2.warpAffine(a,mat,(SIZE,SIZE),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    start=(SIZE-SIDE)//2
    q=b[start+ty:start+ty+SIDE,start+tx:start+tx+SIDE].reshape(-1)
    bank=kernels()
    filters=[crop(cv2.filter2D(p,-1,k),SIDE).reshape(-1) for _,_,k in bank]
    errors,gains=residuals(np.asarray(filters),q)
    j=int(np.argmin(errors))
    shape,label,_=bank[j]
    loss=float(errors[j])
    improve=1-loss/max(float(errors[0]),1.e-8)
    if j==0:improve=0.
    other=min(float(e) for e,(s,_,_) in zip(errors,bank) if s not in ('none',shape))
    gap=1-loss/max(other,1.e-8)
    reason='ok'
    if loss>.30:shape,reason='unknown','model'
    elif not .20<=gains[j]<=2.7:shape,reason='unknown','gain'
    elif improve<.20:shape,reason='none','weak_change'
    elif gap<.08:shape,reason='unknown','shape'
    return Readout(shape,label,dx,dy,1-loss,improve,gap,reason)
