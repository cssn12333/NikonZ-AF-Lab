"""Post hoc check of translation ambiguity in the 2009 camera motion archive."""
from __future__ import annotations
from collections import Counter, defaultdict
from pathlib import Path
import argparse, json
import numpy as np
from .motion import records, convolve, cv2
from .tri_bench import write_csv

MARGIN=32
RANGE=14


def cost(surface,query):
    """Surface with (x+dx,y+dy) compared to the unchanged central query."""
    b=MARGIN
    r=RANGE
    search=surface[b-r:-(b-r),b-r:-(b-r)]
    target=query[b:-b,b:-b]
    den=float(np.sum((target-target.mean())**2))
    if not den>0:raise ValueError('No contrast')
    # Use a direct double-precision transform for cross terms to avoid cancellation.
    from scipy.signal import fftconvolve
    prod=fftconvolve(search,target[::-1,::-1],mode='valid')
    # Integral image of squared values.
    table=np.pad(np.cumsum(np.cumsum(search**2,axis=0),axis=1),((1,0),(1,0)))
    h,w=target.shape
    sums=table[h:,w:]+table[:-h,:-w]-table[h:,:-w]-table[:-h,w:]
    return np.maximum(0,(sums+np.sum(target**2)-2*prod)/den)


def locate(train):
    if not np.isfinite(train).all():raise ValueError('Invalid costs')
    return np.unravel_index(np.argmin(train),train.shape)


def cross(blocks):
    """Do not use the held crop to select its shift."""
    out=[]
    for i,x in enumerate(blocks):
        training=np.mean([v for j,v in enumerate(blocks) if i!=j],axis=0)
        y0,x0=locate(training)
        out.append((float(training[y0,x0]),float(x[y0,x0]),float(np.min(x)),int(x0)-RANGE,int(y0)-RANGE))
    return out


def run(path,output):
    if output.exists():raise FileExistsError(output)
    cv2.setNumThreads(1)
    data=records(path)
    detail=[]
    rows=[]
    for k in range(1,9):
        pairs=[data[i,k][:2] for i in range(5,9)]
        for ori in ('convolution','reflected'):
            line={}
            for candidate in range(9):
                f=data[5,candidate][2] if candidate else np.eye(1)
                if ori=='reflected':f=f[::-1,::-1]
                blocks=[cost(convolve(x,f),y) for x,y in pairs]
                line[candidate]=cross(blocks)
            for j in range(4):
                own=line[k][j]
                baseline=line[0][j]
                chosen=[min(range(1,9),key=lambda i:line[i][j][l]) for l in range(3)]
                rows.append(dict(exposure=k,crop=j+5,orientation=ori,calibrated_cv=round(own[1],8),
                         unblurred_cv=round(baseline[1],8),dx=own[3],dy=own[4],in_sample=round(own[2],8),
                         winner_train=chosen[0],winner_held=chosen[1],winner_fitted=chosen[2],
                         nearest_other_cv=round(min(line[i][j][1] for i in range(1,9) if i!=k),8)))
    for ori in ('convolution','reflected'):
        entries=[v for v in rows if v['orientation']==ori]
        detail.append(dict(orientation=ori,n=len(entries),
                    correct_train=sum(v['winner_train']==v['exposure'] for v in entries),
                    correct_held=sum(v['winner_held']==v['exposure'] for v in entries),
                    correct_fitted=sum(v['winner_fitted']==v['exposure'] for v in entries),
                    better_than_zero=sum(v['calibrated_cv']<v['unblurred_cv'] for v in entries),
                    **{k:round(float(np.median([v[k] for v in entries])),7)
                       for k in ('calibrated_cv','unblurred_cv','in_sample','nearest_other_cv')}))
    output.mkdir(parents=True)
    write_csv(output/'registration.csv',rows)
    write_csv(output/'alignment.csv',detail)
    return detail


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rar',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    print(run(a.rar,a.out))


if __name__=='__main__':main()
