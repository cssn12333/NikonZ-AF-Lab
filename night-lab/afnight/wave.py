"""Three-card stress test with a scalar pupil model. All coefficients illustrative.

No camera-specific optical measurements. Geometric focal steps and peak sharpness
need not agree. This renderer shares the chart and geometric conventions only.
"""
from __future__ import annotations
from functools import lru_cache
import numpy as np
from .tri_target import Setup,squares
from .tri_read import cv2

# micrometers. Equal normalized luminance for a neutral object after the weighted sum.
BANDS=((.46,.12),(.54,.62),(.62,.26))
PROFILES=('ideal','aberration','field','missed_ref')
SS=2


@lru_cache(maxsize=2)
def nodes(grid):
    # Pupil diameter = 150 samples on a 256 DFT. Doubling creates more spatial support.
    if grid not in (256,512):
        raise ValueError('Choose a registered grid')
    length=150*grid//256
    axis=np.arange(-grid//2,grid//2,dtype=np.float32)*np.float32(2/length)
    y,x=np.nonzero(axis[:,None]**2+axis**2 <= 1)
    a,b=axis[x],axis[y]
    r=a*a+b*b
    return y,x,r,(6*r*r-6*r+1),(3*r-2)*a,a*a-b*b,length


def monochrome(diameter, f_effective, pitch_um, wavelength=.54, wave=(0.,0.,0.), grid=256,
               ss=SS, extent=9):
    """PSF on a subpixel grid and total in-window energy fraction before normalization.

    Signed geometric diameter is expressed in detector pixels. f_effective is the
    ratio v / aperture diameter. Wave parameters are unnormalized OPDs in um.
    """
    if (not np.isfinite((diameter,f_effective,pitch_um,wavelength,*wave)).all()
            or min(f_effective,pitch_um,wavelength,ss,extent)<=0):
        raise ValueError("Invalid pupil parameters")
    y,x,r,spherical,coma,astig,length=nodes(grid)
    opd=(diameter*pitch_um/(8*f_effective))*r+wave[0]*spherical+wave[1]*coma+wave[2]*astig
    angle=opd*(2*np.pi/wavelength)
    pupil=np.zeros((grid,grid,2),np.float32)
    pupil[y,x,0]=np.cos(angle)
    pupil[y,x,1]=np.sin(angle)
    field=cv2.dft(pupil)
    power=field[:,:,0]**2+field[:,:,1]**2
    freq=np.r_[0:grid//2,-grid//2:0]
    spacing=wavelength*f_effective/pitch_um*length/grid
    pos=np.rint(freq*spacing*ss).astype(np.int32)
    bound=round(extent*ss)
    mask=np.flatnonzero(abs(pos)<=bound)
    addr=pos[mask]+bound
    width=2*bound+1
    weights=power[np.ix_(mask,mask)]
    values=np.bincount((addr[:,None]*width+addr).ravel(),weights=weights.ravel(),
                       minlength=width**2).reshape(width,width)
    fraction=values.sum()/(grid*grid*len(r))
    return values/values.sum(),float(fraction)


def polychrome(s,subject,focus,wave,axial_px,grid):
    aperture=s.aperture/(1-s.f_mm/focus)
    geom=s.blur_px(subject,focus)
    psf=0
    flux=0
    for lam,weight in BANDS:
        # A hypothetical longitudinal chromatic focus error expressed as signed pixels.
        diameter=geom+axial_px*(lam-.54)/.08
        kernel,fraction=monochrome(diameter,aperture,s.pitch*1000,lam,wave,grid)
        psf+=weight*kernel
        flux+=weight*fraction
    return psf.astype(np.float32),flux


@lru_cache(maxsize=1)
def plate():
    # Independent rasterization with the same vector design on matte paper.
    u=24
    image=np.full((90*u,100*u),231,dtype=np.uint8)
    for white,poly in squares():
        vertices=np.rint((np.array(poly)+(45,45))*u).astype(np.int32)
        cv2.fillPoly(image,[vertices],231 if white else 15,lineType=cv2.LINE_AA)
    return image


def stand(seed,profile):
    """Draw common random quantities in a fixed order before activating conditions."""
    if profile not in PROFILES:raise ValueError(profile)
    gen=np.random.default_rng(seed)
    aberrant=profile!='ideal'
    oblique=profile in ('field','missed_ref')
    sph=gen.uniform(-.21,.21)*aberrant
    coma=gen.uniform(-.18,.18)*aberrant
    astig=gen.uniform(-.22,.22)*aberrant
    axial=gen.uniform(.45,1.35)*aberrant
    sag=gen.uniform(-.42,.42)*oblique
    tilt=gen.uniform(-.22,.22)*oblique
    bias=float(gen.choice([-1,1]))*gen.uniform(.23,.47)*(profile=='missed_ref')
    return dict(spherical=sph,coma=coma,astig=astig,axial=axial,sag=sag,tilt=tilt,
                bias=bias,angles=gen.uniform(-3,3,3),gain=gen.uniform(.88,1,3),
                height=gen.uniform(-.06,.06,3),phase=gen.uniform(-.4,.4,3),
                smear=gen.uniform(.28,.56),slope=gen.uniform(-.08,.08))

def render(s:Setup,step:float,rig,seed,grid=256):
    """Render one crop including complete cards. No generator state sent to measure."""
    s.validate()
    g=np.random.default_rng(seed)
    near=s.object_position(1)
    focus=s.object_position(step)
    v=s.sensor_position(focus)
    sep=144*v/(near*s.pitch)
    side_max=80*v/(near*s.pitch)
    size=int(np.ceil(1.55*side_max+22))
    size+=size%2
    half=round(sep)+size//2
    im=np.full((size,2*half),.46,np.float32)
    truth=[]
    minflux=1.
    jitter=g.uniform(-.45,.45,(3,2))
    for i,x in enumerate([-1,0,1]):
        subject=s.object_position(-x)
        side=s.side_px(subject,focus)
        local_focus=s.object_position(step+rig['sag']*x*x+rig['tilt']*x)
        wave=(rig['spherical'],x*rig['coma'],x*x*rig['astig'])
        kernel,flux=polychrome(s,subject,local_focus,wave,rig['axial'],grid)
        minflux=min(minflux,flux)
        dx=rig['phase'][i]+jitter[i,0]
        dy=rig['height'][i]*side+jitter[i,1]
        r=cv2.getRotationMatrix2D((1080.,1080.),rig['angles'][i],SS*side/(24*80))
        r[:,2]+=np.array([size/2+dx,size/2+dy])*SS-1080.
        patch=cv2.warpAffine(plate(),r,(size*SS,size*SS),flags=cv2.INTER_LINEAR,borderValue=117)
        white=patch.astype(np.float32)/255
        # Blur the print/cover separately from diffraction. filter2D is correlation.
        white=cv2.GaussianBlur(white,(0,0),rig['smear']*SS)
        white=cv2.filter2D(white,-1,kernel[::-1,::-1])
        white=cv2.resize(white,(size,size),interpolation=cv2.INTER_AREA)
        left=half+round(x*sep)-size//2
        im[:,left:left+size]=white*rig['gain'][i]
        truth.append(dict(x=left+size/2+dx,y=size/2+dy,side=side))
    im*=np.linspace(1-rig['slope'],1+rig['slope'],2*half,dtype=np.float32)
    light=g.uniform(.86,.98)
    level=im*(light*3600)
    level+=g.standard_normal(level.shape,dtype=np.float32)*np.sqrt(level+9)
    value=np.clip(level/3600,0,1)**(1/2.2)
    luma=np.rint(255*value).astype(np.uint8)
    ok,jpg=cv2.imencode('.jpg',luma,[cv2.IMWRITE_JPEG_QUALITY,93])
    if not ok:raise RuntimeError("JPEG failed")
    return cv2.imdecode(jpg,cv2.IMREAD_GRAYSCALE),truth,minflux
