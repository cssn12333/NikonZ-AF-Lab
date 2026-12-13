"""A forward model for three printed depth witnesses. Never a Nikon calibration."""
from __future__ import annotations

import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
try:
    import cv2
except ImportError:
    # A workspace-local install is optional. No network access.
    deps=Path(__file__).resolve().parents[2]/"private/night/geometry/deps"
    if not deps.is_dir():
        raise
    sys.path.insert(0,str(deps))
    import cv2
from .tri_target import Setup,squares


def disc_kernel(radius, taper=0.0, oval=1.0):
    """Approximate flux integration over a disk using 7x7 subpixels."""
    if radius<0 or not 0<=taper<=1 or oval<=0:
        raise ValueError("Invalid PSF")
    if radius<=.12:
        return np.ones((1,1),np.float32)
    r=math.ceil(radius*max(oval,1.0))
    g=(np.arange(-7*r-3,7*r+4,dtype=np.float64)/7)
    d=((g[None,:]/oval)**2+g[:,None]**2)/radius**2
    a=np.maximum(0,np.where(d<=1,1-taper*d,0))
    k=a.reshape(2*r+1,7,2*r+1,7).mean(axis=(1,3))
    return (k/k.sum()).astype(np.float32)


def motion_kernel(length,angle):
    """Unit-integral, approximately uniform exposure to a straight movement."""
    if length<0:
        raise ValueError("Negative motion")
    if length<.1:
        return np.ones((1,1),np.float32)
    r=math.ceil(length/2)+1
    k=np.zeros((2*r+1,2*r+1),np.float64)
    b=np.linspace(-length/2,length/2,1+math.ceil(20*length))
    xx=r+b*math.cos(angle)
    yy=r+b*math.sin(angle)
    x=xx.astype(int)
    y=yy.astype(int)
    for i in (0,1):
        for j in (0,1):
            np.add.at(k,(y+i,x+j),(1-abs(xx-x-j))*(1-abs(yy-y-i)))
    return (k/k.sum()).astype(np.float32)


@lru_cache(maxsize=1)
def paper():
    # Canonical artwork at 32 samples/mm on a 96 mm domain. Mount is white.
    size=3072
    base=np.full((size,size),255,dtype=np.uint8)
    for v,shape in squares():
        p=np.rint((np.asarray(shape)+48)*32).astype(np.int32)
        cv2.fillPoly(base,[p],int(v*255))
    return base


def projected(scenes, step, i):
    near=scenes.object_position(1)
    focus=scenes.object_position(step)
    object_mm=scenes.object_position(1-i)
    side=scenes.side_px(object_mm,focus)
    sep=144*scenes.sensor_position(focus)/near/scenes.pitch
    return side,sep,abs(scenes.blur_px(object_mm,focus))


def raw_patch(side,diameter,theta,offset,base,motion,angle,aspect,ss,edge,taper):
    # Filter before sensor binning. Black print and white paper are linear reflectances.
    h=round(side*1.36)+16
    h+=h%2
    n=h*ss
    t=cv2.getRotationMatrix2D((1536,1536),theta,side*ss/2560)
    t[0,2]+=n/2-1536+offset[0]*ss
    t[1,2]+=n/2-1536+offset[1]*ss
    sharp=cv2.warpAffine(paper(),t,(n,n),flags=cv2.INTER_LINEAR,borderValue=255)
    # Use integer intermediates only for the rasterization pass.
    lin=sharp.astype(np.float32)*(0.82/255)+0.045
    lin=cv2.GaussianBlur(lin,(0,0),ss*base)
    if diameter*ss>.3:
        k=disc_kernel(diameter*ss/2,taper=taper,oval=edge)
        lin=cv2.filter2D(lin,-1,k)
    if motion*ss>.1:
        lin=cv2.filter2D(lin,-1,motion_kernel(motion*ss, angle))
    if ss>1:
        lin=cv2.resize(lin,(h,h),interpolation=cv2.INTER_AREA)
    if abs(aspect-1)>.00001:
        mat=np.array([[aspect,0,h*(1-aspect)/2],[0,1,0]],np.float32)
        lin=cv2.warpAffine(lin,mat,(h,h),flags=cv2.INTER_LINEAR,borderValue=.865)
    return lin


PROFILES=("base","shake","dim","processing","tilt","side_glare","wrong_reference")


def generate(s: Setup, step: float, seed: int, profile="base", ss=2, rig=0):
    """Return gray image and private generator info. No truth enters the detector."""
    if profile not in PROFILES or ss not in (1,2,3,4):
        raise ValueError(profile)
    s.validate()
    rng=np.random.default_rng(seed)
    stand=np.random.default_rng(rig+81723)
    worst=profile in ("tilt","wrong_reference")
    dx=stand.uniform(-.07,.07,size=3)
    # Lens setting error affects all exposures equally within one fixed rig.
    angles=stand.uniform(-3.0,3.0,size=3)
    base=stand.uniform(.52,.91,size=3)
    aspect=stand.uniform(.987,1.0,size=3)
    gains=stand.uniform(.90,1.02,size=3)
    if worst:
        angles+=rng.uniform(-7,7,size=3)
        aspect*=rng.uniform(.915,.985,size=3)
    motion=rng.uniform(0,.55)
    gamma=rng.uniform(1.95,2.35)
    light=rng.uniform(.88,1.06)
    electrons=4500.
    read=3.
    unsharp=.15
    quality=95
    if profile=="dim":
        light=rng.uniform(.23,.47)
        electrons=500.
        read=5.
        quality=85
    elif profile=="shake":
        motion=rng.uniform(1.8,5.0)
    elif profile=="processing":
        gamma=rng.uniform(1.65,2.65)
        quality=int(rng.integers(52,88))
        unsharp=rng.uniform(.0,1.15)
    elif profile=="side_glare":
        idx=int(rng.choice([0,2]))
        gains[idx]*=rng.uniform(.45,.7)
        base[idx]+=rng.uniform(.85,1.6)
    elif profile=="wrong_reference":
        # Negative control for violated calibration, not a physical model of focus drift.
        base=rng.uniform(.5,1.8,size=3)
        gains=rng.uniform(.6,1.16,size=3)
    angle=rng.uniform(0,math.pi)
    geo=[]
    for i in range(3):
        side,sep,diameter=projected(s,step,i)
        scale=1+dx[i]*.08
        if profile=="wrong_reference":
            scale*=1.12
        geo.append((side*scale,sep,diameter))
    spacing=geo[0][1]
    h=int(math.ceil(spacing*1.04+36))
    w=int(math.ceil(spacing*2+h))
    im=np.full((h,w),.865,dtype=np.float32)
    ground=[]
    for i,(side,sep,diameter) in enumerate(geo):
        xy=[int(w/2+sep*(i-1)+side*dx[i]*.2), int(h/2+side*dx[i])]
        offsets=rng.uniform(-.5,.5,size=2)
        patch=raw_patch(side,diameter,angles[i],offsets,base[i],motion,angle,
                        aspect[i],ss, 1.+.03*(i-1),.35 if worst else .05)
        x,y=xy[0]-patch.shape[1]//2,xy[1]-patch.shape[0]//2
        if x<0 or y<0 or x+patch.shape[1]>w or y+patch.shape[0]>h:
            raise RuntimeError("Clipped chart")
        im[y:y+patch.shape[0],x:x+patch.shape[1]]=patch*gains[i]
        ground.append(dict(x=xy[0]+float(offsets[0]),y=xy[1]+float(offsets[1]),
                           side=side,diameter=diameter))
    power=im*(light*electrons)
    # Normal approximation to shot noise plus read noise; no claim of a sensor noise curve.
    noisy=power+rng.standard_normal(im.shape,dtype=np.float32)*np.sqrt(power+read*read)
    tone=np.maximum(noisy/electrons,0)**(1/gamma)
    if unsharp>0:
        tone+=unsharp*(tone-cv2.GaussianBlur(tone,(0,0),.9))
    gray=np.clip(np.rint(tone*255),0,255).astype(np.uint8)
    ok,encoded=cv2.imencode(".jpg",gray,[cv2.IMWRITE_JPEG_QUALITY,quality])
    if not ok: raise RuntimeError("JPEG encoding")
    gray=cv2.imdecode(encoded,cv2.IMREAD_GRAYSCALE)
    return gray,dict(cards=ground,motion=motion,angle=angle,quality=quality)
