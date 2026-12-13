"""Synthetic relative-blur stress test on photographic textures with matched controls."""
from __future__ import annotations
import numpy as np
from pathlib import Path
from collections import Counter
import argparse, json, time, csv, io, gzip
from .forest import metadata,digest
from .texture import crop,compare,scores,patches,asgray
from .reblur import read,cv2

HERE=Path(__file__).resolve()
PROTO=HERE.parents[1]/'examples/reblur/protocol.json'
CFG=json.loads(PROTO.read_text('utf8'))
SHAPES=('none','round','line','unknown')
FLAVORS=CFG['profiles']


def stamp():
    return {p.name:digest(p.read_text('utf8').encode()) for p in [
        PROTO,HERE,*[HERE.with_name(n+'.py') for n in ('forest','texture','tri_optics','reblur')]]}


def kernel(xs,ys):
    """A normalized raster footprint, binned by area of a bilinear tent."""
    x=np.asarray(xs).ravel()+7
    y=np.asarray(ys).ravel()+7
    a=np.floor(x).astype(int)
    b=np.floor(y).astype(int)
    if min(a.min(),b.min())<0 or max(a.max(),b.max())>=14:raise ValueError('Kernel clipped')
    out=np.zeros((15,15),float)
    for i in (0,1):
        for j in (0,1):
            w=(1-np.abs(x-a-i))*(1-np.abs(y-b-j))
            np.add.at(out,(b+j,a+i),w)
    return (out/out.sum()).astype(np.float32)


def reference_family(rng):
    # Uniform deterministic sampling of an elliptical pupil with angular dispersion.
    k=np.arange(800)
    phi=k*np.pi*(3-np.sqrt(5))
    cos,sin=np.cos(phi),np.sin(phi)
    radius=np.sqrt((.5+k)/len(k))
    angle=rng.uniform(0,np.pi)
    c,s=np.cos(angle),np.sin(angle)
    stretch=rng.uniform(.87,1.10)
    u,v=radius*cos,radius*sin*stretch
    big=rng.uniform(1.85,3.35)
    small=rng.uniform(.72,1.3)
    roundish=kernel(big*(c*u-s*v),big*(s*u+c*v))
    slight=kernel(small*(c*u-s*v),small*(s*u+c*v))
    support=np.linspace(-.5,.5,143)
    distance=rng.uniform(4.0,8.0)
    bend=rng.uniform(-.47,.47)*(4*support**2-1/3)
    line=kernel(distance*c*support-s*bend,distance*s*support+c*bend)
    # Multiple changes of direction create a bounded compact motion pattern.
    phase=rng.uniform(0,np.pi)
    h=np.linspace(0,2*np.pi,211)
    xx=2.5*np.cos(h)+.50*np.sin(3*h+phase)
    yy=1.7*np.sin(h+phase)+.67*np.sin(5*h)
    complex_path=kernel(xx,yy)
    return dict(round=roundish,small=slight,line=line,mixed=roundish,complex=complex_path)


def jpeg(q,quality):
    ok,v=cv2.imencode('.jpg',q,[cv2.IMWRITE_JPEG_QUALITY,quality])
    if not ok:raise ValueError('JPEG')
    return cv2.imdecode(v,cv2.IMREAD_GRAYSCALE)


def batch(gray,identifier,rep):
    rng=np.random.default_rng([CFG['seed'],identifier,rep])
    dx,dy=rng.uniform(-4.25,4.25,2)
    physical=reference_family(rng)
    delta=rng.uniform(.57,.82)
    normal=rng.uniform(.93,1.05)
    gamma=rng.uniform(1.87,2.42)
    power=rng.uniform(.88,1.12)
    scale=rng.uniform(.936,1.064)
    strength=rng.uniform(.5,2.2)
    texture=gray.astype(np.float32)
    ref=asgray(texture+rng.normal(0,strength,gray.shape))
    shifted=rng.normal(0,strength,gray.shape)
    lowered=int(rng.integers(44,74))
    # Treat the existing image as a texture; apply kernels in transformed intensity.
    lin=(texture/255)**gamma
    for name in FLAVORS:
        magnification=scale if name in ('scale','mixed') else 1.
        m=cv2.getRotationMatrix2D((33.5,33.5),0,magnification)
        m[:,2]+=(dx,dy)
        tmp=cv2.warpAffine(lin,m,(68,68),flags=cv2.INTER_LANCZOS4,borderMode=cv2.BORDER_REFLECT_101)
        if name in physical:
            tmp=cv2.filter2D(tmp,-1,physical[name][::-1,::-1])
        if name=='mixed':
            tmp+=.45*(tmp-cv2.GaussianBlur(tmp,(0,0),1.1))
        gain=delta if name in ('gain','mixed') else normal
        tone=power if name in ('mixed','scale','gain') else 1.
        query=asgray(gain*255*np.clip(tmp,0,1)**(tone/gamma)+shifted)
        if name in ('jpeg','mixed'):query=jpeg(query,lowered)
        yield name,ref,query,dx,dy


def quantize(v):return round(v,5) if v is not None else None


def evaluate(gray,key,group,split):
    for rep in range(CFG['repeats']):
        for name,ref,q,x,y in batch(gray,int(key.split('_')[-1]),rep):
            out=read(ref,q)
            base=scores(ref,(0,0))
            fixed=scores(q,(0,0))
            if out.dx is None:
                aligned=(-1.,-1.)
                error=None
            else:
                aligned=scores(q,(round(out.dx),round(out.dy)))
                error=float(np.hypot(out.dx-x,out.dy-y))
            yield dict(image=key,group=group,split=split,rep=rep,profile=name,
                       shape=out.shape,kernel=out.kernel,reason=out.reason,
                       fit=quantize(out.fit),improvement=quantize(out.improvement),
                       margin=quantize(out.margin),error=quantize(error),
                       fixed_drop=compare(base[0],fixed[0])[1],
                       aligned_drop=compare(base[0],aligned[0])[1],
                       scaled_drop=compare(base[1],aligned[1])[1])


def write(path,rows):
    mem=io.StringIO(newline='')
    w=csv.DictWriter(mem,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    tmp=path.with_suffix('.part')
    tmp.write_bytes(gzip.compress(mem.getvalue().encode(),compresslevel=5,mtime=0))
    tmp.replace(path)


def rows_from(path):
    with gzip.open(path,'rt',encoding='utf8',newline='') as f:
        yield from csv.DictReader(f)


def run(source,archive,out):
    cv2.setNumThreads(1)
    ident=stamp()
    marker=out/'frozen.json'
    if marker.exists():
        if json.loads(marker.read_text('utf8'))!=ident:raise ValueError('Changed inputs')
    else:
        out.mkdir(exist_ok=False,parents=True)
        (out/'parts').mkdir()
        marker.write_text(json.dumps(ident,indent=2)+'\n','utf8',newline='\n')
    timer=time.perf_counter()
    count=0
    totals=Counter()
    for key,g,s,gray in patches(metadata(source),archive,totals):
        path=out/'parts'/(key+'.csv.gz')
        if path.exists():
            rows=list(rows_from(path))
        else:
            rows=list(evaluate(gray,key,g,s))
            write(path,rows)
        if (any(r['image']!=key or r['group']!=g or r['split']!=s for r in rows)
                or [r['profile'] for r in rows]!=FLAVORS*CFG['repeats']):
            raise ValueError(key)
        count+=1
        if count%5==0 or count==1:print('Patches',count,'elapsed',round(time.perf_counter()-timer,2),flush=True)
    if ident!=stamp() or count!=189:raise ValueError('Unexpected change')
    print(count,'images,',count*len(FLAVORS)*CFG['repeats'],'paired observations.',flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--archive',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    run(a.data,a.archive,a.out)


if __name__=='__main__':main()
