"""External check of a frozen relative-blur reader on real motion exposures."""
from __future__ import annotations
import argparse, io, json, math, shutil, subprocess, csv
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from scipy.io import loadmat
from .forest import digest
from .reblur import read, cv2
from .reblur_bench import SHAPES, stamp
from .texture import compare, scores, asgray
from .tri_bench import write_csv

ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'examples/motion/protocol.json').read_text('utf8'))


def records(path):
    if path.stat().st_size!=CFG['bytes'] or digest(path.read_bytes())!=CFG['sha256']:
        raise ValueError("Archive changed")
    tar=shutil.which('bsdtar') or shutil.which('tar')
    if not tar:raise FileNotFoundError('Requires bsdtar with support for this release')
    records={}
    for i in range(5,9):
        for k in range(1,9):
            part=f'Levin09blurdata/im{i:02d}_flit{k:02d}.mat'
            buf=subprocess.check_output([tar,'-xOf',str(path.resolve()),part],timeout=20)
            doc=loadmat(io.BytesIO(buf),variable_names=['x','y','f'])
            x,y,f=(doc[n] for n in ('x','y','f'))
            if (x.shape!=y.shape or x.shape!=(255,255) or max(f.shape)>63 or
                    any(not np.isfinite(z).all() for z in (x,y,f)) or
                    abs(f.sum()-1)>1.e-5 or f.min() < -1.e-8):
                raise ValueError(part)
            records[i,k]=x,y,f,digest(buf)
    return records


def convolve(x,f):
    return cv2.filter2D(x,-1,f[::-1,::-1],borderType=cv2.BORDER_REFLECT_101)


def dep(f):
    """RMS principal distances of the calibrated energy distribution."""
    y,x=np.indices(f.shape)
    dx=x-np.sum(f*x)
    dy=y-np.sum(f*y)
    xy=float(np.sum(f*dx*dy))
    m=np.asarray([[np.sum(f*dx*dx),xy],[xy,np.sum(f*dy*dy)]])
    short,long=np.sqrt(np.maximum(np.linalg.eigvalsh(m),0))
    return dict(rows=f.shape[0],cols=f.shape[1],major=round(float(long),5),
                minor=round(float(short),5),axis_ratio=round(float(long/short),5) if short>0 else None)


def block(v,d):
    h,w=v.shape
    return v[:h//d*d,:w//d*d].reshape(h//d,d,w//d,d).mean(axis=(1,3))


def patch(source,x,y):
    return asgray(source[y-34:y+34,x-34:x+34]*255)


def nssd(pred,y):
    difference=(pred-y)[32:-32,32:-32]
    ref=y[32:-32,32:-32]
    return float(np.sum(difference**2)/np.sum((ref-ref.mean())**2))


def compare_shapes(a,b):
    q=read(a,b)
    _,t=compare(scores(a,(0,0))[0],scores(b,(0,0))[0])
    return dict(shape=q.shape,reason=q.reason,ten_half=t)


def describe(rows):
    n=len(rows)
    by=Counter(t['shape'] for t in rows)
    drop=[r['ten_half'] for r in rows]
    return dict(n=n,**{k:by[k] for k in SHAPES},ten_half=sum(t==1 for t in drop),
                ten_unavailable=drop.count(None))


def tests(summary):
    return dict(round_ok=summary['round']*10<=summary['n'],
                line_ok=summary['line']*10>=summary['n']*6,
                unknown_ok=summary['unknown']*4<=summary['n'])


def run(archive,dest):
    if dest.exists():raise FileExistsError(dest)
    freeze=json.loads((ROOT/'examples/reblur/frozen.json').read_text('utf8'))
    if stamp()!=freeze:raise ValueError("Frozen reader mismatch")
    cv2.setNumThreads(1)
    data=records(archive)
    checks=[]
    captures=[]
    positions=(47,127,207)
    for (scene,exposure),(x,y,f,sha) in sorted(data.items()):
        synthetic=convolve(x,f)
        errors=[nssd(convolve(x,data[scene,j][2]),y) for j in range(1,9)]
        row=dict(crop=scene,exposure=exposure,mat_sha256=sha,
                 x_sha256=digest(x.astype('<f8').tobytes()),f_sha256=digest(f.astype('<f8').tobytes()),
                 **dep(f),same=round(nssd(synthetic,y),7),reflected=round(nssd(convolve(x,f[::-1,::-1]),y),7),
                 identity=round(nssd(x,y),7),best_fit=1+int(np.argmin(errors)),
                 closest_other=round(min(t for j,t in enumerate(errors,1) if j!=exposure),7))
        checks.append(row)
        for arm,v in (('measured',y),('reconvolved',synthetic),('identity',x)):
            for stride in (1,2,3):
                a=block(x,stride)
                b=block(v,stride)
                center=len(a)//2
                for col in positions if stride==1 else [center]:
                    for top in positions if stride==1 else [center]:
                        obs=compare_shapes(patch(a,col,top),patch(b,col,top))
                        captures.append(dict(crop=scene,exposure=exposure,arm=arm,stride=stride,
                                       col=col,row=top,central=int(col==center==top),**obs))
    metrics=[]
    results=[]
    for arm in ('measured','reconvolved','identity'):
        for stride,central in ((1,False),(1,True),(2,True),(3,True)):
            values=[r for r in captures if r['arm']==arm and r['stride']==stride and (not central or r['central'])]
            if len(values)!=(32 if central else 288):raise ValueError("Unexpected cohort")
            s=describe(values)
            metrics.append(dict(arm=arm,stride=stride,central=int(central),**s,
                               **(tests(s) if arm=='measured' else dict.fromkeys(tests(s)))))
            for exp in range(1,9):
                here=[r for r in values if r['exposure']==exp]
                results.append(dict(arm=arm,stride=stride,central=int(central),exposure=exp,**describe(here)))
    summary=dict(archive=CFG['sha256'],unique_x=len({r['x_sha256'] for r in checks}),
                 unique_f=len({r['f_sha256'] for r in checks}),total_exposures=8,total_crops=32,
                 identical_per_id=all(len({r['f_sha256'] for r in checks if r['exposure']==e})==1 for e in range(1,9)),
                 best_matching=sum(r['exposure']==r['best_fit'] for r in checks),
                 medians={k:round(float(np.median([r[k] for r in checks])),6)
                          for k in ['same','identity','reflected','closest_other']},primary=metrics[0])
    dest.mkdir(parents=True)
    for stem,table in [('controls',checks),('outcomes',captures),('summary',metrics),('by_exposure',results)]:
        write_csv(dest/(stem+'.csv'),table)
    (dest/'checks.json').write_text(json.dumps(summary,indent=2)+'\n','utf8',newline='\n')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rar',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    print(run(args.rar,args.out))


if __name__=='__main__':main()
