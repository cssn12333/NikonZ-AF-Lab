"""Repeat the fixed blue-row test with dnglab output and audit all prediction errors."""
from __future__ import annotations
import argparse, csv, hashlib
from pathlib import Path
import numpy as np
from .raw_dither import identity_header, decode, stats
from .row_replica import matrix_sha
from .rows import HERE, gate, sources, residual, metrics, rotate_test


def read(stem):
    with (HERE/(stem+'.csv')).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',type=Path,nargs='+',required=True)
    p.add_argument('--dnglab',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--include-reviews',action='store_true')
    a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    manifest={str(i)+'.NEF':meta['sha'] for i,meta in sources().items()}
    criteria={r['id']+'.NEF':r for r in read('primary')}
    black={r['id']+'.NEF':int(r['black']) for r in read('files')}
    if a.include_reviews:
        for r in read('checked'):
            manifest[r['file']]=r['sha256']
        for r in read('holdout'):
            criteria[r['file']]=r
            black[r['file']]=1008
    hashes={r['file']:r for r in read('decoders')}
    effects=[]
    shifts=[]
    for name,sha in manifest.items():
        paths=[folder/name for folder in a.inputs if (folder/name).is_file()]
        if len(paths)!=1:raise ValueError('Expected exactly one source '+name)
        src=paths[0]
        blob=src.read_bytes()
        if hashlib.sha256(blob).hexdigest()!=sha:raise ValueError('Digest mismatch')
        seed=identity_header(blob)
        original,other=decode(src,a.dnglab.resolve())
        if (matrix_sha(original)!=hashes[name]['rawpy_sha256']
              or matrix_sha(other)!=hashes[name]['dnglab_sha256']):raise ValueError('Decode fingerprint')
        test=stats(original,other,seed)
        effects.append(dict(file=name,**test))
        r=criteria[name]
        idx=int(r['id'])
        data=residual(other[1::2,1::2],black[name],16383)
        m,negative,_=metrics(data)
        pct=100*(1-np.exp(m))
        k=(int(r['tested'])-1)//2
        n=len(data['contrast'])
        strict=bool(m[k]<np.delete(m,k).min())
        tail=rotate_test(data,k,24613+idx,r['selected']=='True')['tail']
        raw=float(r['reduction_pct'])
        shifts.append(dict(file=name,phase=int(r['tested']),best=1+2*int(np.argmin(m)),strict_minimum=strict,
                           rawpy_pct=raw,dnglab_pct=round(pct[k],6),change_pp=round(pct[k]-raw,6),
                           negative_pct=round(negative[k],6),n=n,tail=tail,
                           passed=gate(n,strict,pct[k],negative[k],tail) if r['passed']!='' else ''))
        print(name,test['remaining'],shifts[-1]['change_pp'],flush=True)
    a.out.mkdir(parents=True)
    for key,rows in [('prediction',effects),('decoder_change',shifts)]:
        with (a.out/(key+'.csv')).open('w',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)


if __name__=='__main__':main()
