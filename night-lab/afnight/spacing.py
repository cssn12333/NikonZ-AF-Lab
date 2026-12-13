"""Paired card-spacing sensitivity under measured motion-kernel shapes.

Computes only synthetic observations. The original scripts and observations are
not modified. Measurements remain on the tri_session display decision scale.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import numpy as np
from .tri_read import cv2
from .tri_target import Setup
from .tri_session import record, classify_all
from .wave import stand,render
from .motion import records

MOD=Path(__file__).resolve()
PLAN=MOD.parents[1]/'examples/spacing/protocol.json'
CFG=json.loads(PLAN.read_text('utf8'))
GAPS=CFG['gaps_px']
BLURS=CFG['rms_radius_px']
DEMANDS=CFG['center_demand_px']
NREP=CFG['replicates']
PARAM=CFG['setups']
PATHS=CFG['kernel_id']
REPS=CFG['draws_per_path']


def hashes():
    files=[PLAN,MOD]+[MOD.with_name(k+'.py') for k in
                      ('wave','tri_read','tri_vote','tri_session','tri_target','motion')]
    return {p.name:hashlib.sha256(p.read_text('utf8').encode()).hexdigest() for p in files}


def impulses(f,angle):
    if np.min(f)<-1.e-8 or not np.isclose(f.sum(),1):raise ValueError("Bad PSF")
    y,x=np.nonzero(f>0)
    weight=f[y,x].astype(float)
    weight/=weight.sum()
    x=x-np.dot(x,weight)
    y=y-np.dot(y,weight)
    c,s=math.cos(angle),math.sin(angle)
    # Use f as a correlation mask. Equivalently, use the reflected PSF for convolution.
    return x*c-y*s,x*s+y*c,weight


def grid_kernel(f,angle,radial):
    """Bilinear mass splatting. Choose scale for the *discrete* RMS radius."""
    if radial<0:raise ValueError('Negative radius')
    if radial==0:return np.ones((1,1),np.float32)
    x,y,w=impulses(f,angle)
    rms=math.sqrt(float(np.dot(x*x+y*y,w)))
    if rms<.1:raise ValueError('Degenerate kernel')
    lo,hi=0.,radial/rms
    for _ in range(26):
        t=.5*(lo+hi)
        xx=x*t
        yy=y*t
        a,b=xx-np.floor(xx),yy-np.floor(yy)
        # Bilinear splatting adds fractional-bin variance per element, per axis.
        second=t*t*rms*rms+np.dot(w,a*(1-a)+b*(1-b))
        if second<radial**2:lo=t
        else:hi=t
    radius=math.ceil(max(np.max(np.abs(xx)),np.max(np.abs(yy))))+1
    n=radius*2+1
    k=np.zeros((n,n),np.float64)
    ix=np.floor(xx).astype(int)
    iy=np.floor(yy).astype(int)
    for xoff in (0,1):
        for yoff in (0,1):
            weights=w*(1-np.abs(xx-ix-xoff))*(1-np.abs(yy-iy-yoff))
            np.add.at(k,(iy+radius+yoff,ix+radius+xoff),weights)
    j,i=np.indices(k.shape)
    m2=np.sum(k*((i-radius)**2+(j-radius)**2))
    if (abs(math.sqrt(m2)-radial)>2.e-5 or not np.isclose(k.sum(),1)
            or max(abs(np.sum(k*(u-radius))) for u in [i,j])>1.e-6):
        raise ValueError('PSF moment mismatch')
    return k.astype(np.float32)


def apply(image,k):
    if k.shape==(1,1):return image
    a=(image.astype(np.float32)/255)**2.2
    b=cv2.filter2D(a,-1,k,borderType=cv2.BORDER_REFLECT_101)
    return np.rint(255*np.clip(b,0,1)**(1/2.2)).astype(np.uint8)


def jobs(pilot=False):
    return [(i,k,r) for r in range(1 if pilot else REPS) for k in PATHS for i in range(len(PARAM))]


def name(job):return 's%d_k%d_r%02d.csv'%job


def schedule(job):
    i,k,r=job
    serial=(i*len(PATHS)+k-1)*REPS+r
    first=CFG['noise_seed']+100*serial
    rand=np.random.default_rng(CFG['rig_seed']+serial+121212)
    bound=CFG['reference_jitter_px']
    ref=[(g,step,float(rand.uniform(-bound,bound)),first+a*3+j)
         for a,(g,step) in enumerate((('NEAR',1),('MF',0),('FAR',-1))) for j in range(3)]
    inp=[(d,j,first+9+h*NREP+j,float(rand.uniform(0,2*np.pi)))
         for h,d in enumerate(DEMANDS) for j in range(NREP)]
    return CFG['rig_seed']+serial,ref,inp


def run_one(job,path,kernels):
    cv2.setNumThreads(1)
    i,k,r=job
    dest=path/'parts'/name(job)
    if dest.exists():
        with dest.open(encoding='utf8',newline='') as stream:
            data=list(csv.DictReader(stream))
        if len(data)!=168:raise ValueError('Bad partial')
        return name(job),'cached'
    seed,anchors,queries=schedule(job)
    baseline=stand(seed,'field')
    psfs={(d,j,m):grid_kernel(kernels[k],a,m) for d,j,_,a in queries for m in BLURS}
    out=[]
    for gap in GAPS:
        setup=Setup(*PARAM[i],diameter_px=gap)
        fixture={**baseline,'sag':baseline['sag']*4/gap,'tilt':baseline['tilt']*4/gap}
        items=[]
        minflux=1.
        for group,level,err,rng in anchors:
            im,_,flux=render(setup,level+err/gap,fixture,rng)
            minflux=min(minflux,flux)
            items.append(record(group,str(rng),im))
        for d,j,rng,_ in queries:
            im,_,flux=render(setup,d/gap,fixture,rng)
            minflux=min(minflux,flux)
            for radius in BLURS:
                blurred=apply(im,psfs[d,j,radius])
                row=record('query',str(rng),blurred)
                row.update(step=d,sample=j,radius=radius)
                items.append(row)
        scores=classify_all(items,synthetic=True)
        for v in scores['rows']:
            if v['group']!='query':continue
            out.append(dict(setup=i,motion=k,rep=r,gap=gap,demand=v['step'],sample=v['sample'],
                            rms=v['radius'],seed=int(v['file']),display=v['display'],guarded=v['guarded'],
                            flags='|'.join(v['flags']),reason=v['reason'],cal=int(bool(scores['calibration'])),
                            flux=round(minflux,7)))
    if len(out)!=168:raise ValueError("Design mismatch")
    tmp=dest.with_suffix('.part')
    with tmp.open('w',encoding='utf8',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    tmp.replace(dest)
    return name(job),'done'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rar',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    p.add_argument('--pilot',action='store_true')
    a=p.parse_args()
    root=a.out.resolve()
    marker=root/'frozen.json'
    freeze=dict(pilot=a.pilot,hashes=hashes())
    if marker.exists():
        if json.loads(marker.read_text('utf8'))!=freeze:raise ValueError("Input changed")
    else:
        root.mkdir(parents=True,exist_ok=False)
        (root/'parts').mkdir()
        marker.write_text(json.dumps(freeze,indent=2)+'\n','utf8',newline='\n')
    source=records(a.rar)
    kernels={k:source[5,k][2] for k in PATHS}
    if not all(np.array_equal(entry[2],kernels[k]) for (i,k),entry in source.items()):
        raise ValueError('Expected one common kernel per exposure')
    tasks=jobs(a.pilot)
    t=time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for n,(job,state) in enumerate(pool.map(partial(run_one,path=root,kernels=kernels),tasks),1):
            print(n,'/',len(tasks),job,state,round(time.perf_counter()-t,1),'s',flush=True)
    if hashes()!=freeze['hashes']:raise ValueError("Source change")
    print("Ready for afnight.spacing_stats",flush=True)


if __name__=='__main__':main()
