"""Phase-locked RAW residuals. Works only on the locally provided, hash-matched mosaics."""
from __future__ import annotations
import argparse, csv, hashlib, json, math, warnings
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/'examples/rows'
PLAN=json.loads((HERE/'protocol.json').read_text('utf8'))
Z5=PLAN['files']
OTHER=PLAN['exploratory']
CFA=((0,0,'R'),(0,1,'G1'),(1,0,'G2'),(1,1,'B'))
TILE=48
MARGIN=24


def sources():
    z=json.loads((ROOT.parent/'af-lab/examples/z5/fixtures.json').read_text('utf8'))['cases']
    data={r['id']:{'sha':r['archive_nef_sha256'],'model':'Z5II','offset':r['crop_hi_speed'][-1],
                   'size':r['crop_hi_speed'][3:5]} for r in z if r['id'] in Z5}
    with (HERE/'refs.csv').open('r',encoding='utf8',newline='') as f:
        for r in csv.DictReader(f):
            data[int(r['id'])]=dict(sha=r['archive_nef_sha256'],model=r['model'],offset=0,size=None)
    if set(data)!=set(Z5+OTHER):raise ValueError('File list changed')
    return data


def blocks(a):
    h,w=a.shape
    if h%TILE or w%TILE:raise ValueError('Incomplete tiles')
    return a.reshape(h//TILE,TILE//6,6,w//TILE,TILE).transpose(0,3,2,1,4).reshape(h//TILE,w//TILE,6,-1)


def residual(plane,black,white,axis=1,lag=1):
    if (plane.ndim!=2 or axis not in (0,1) or lag not in (1,2)
            or min(plane.shape)<2*MARGIN+TILE or not 0<=black<white):raise ValueError('Input geometry')
    h,w=((n-2*MARGIN)//TILE*TILE for n in plane.shape)
    def take(delta):
        y=MARGIN+(0 if axis else delta)
        x=MARGIN+(delta if axis else 0)
        return plane[y:y+h,x:x+w].astype(np.int32)
    def ok(a):return (a>black+32)&(a<.95*white)
    a,b,c=take(-lag),take(0),take(lag)
    v=blocks(ok(a)&ok(b)&ok(c))
    raw=blocks(np.abs(b*2-a-c))
    n=v.sum(axis=3)
    keep=(n>=192).all(axis=2)
    # Discard the whole tile if even one phase lacks support.
    loc=np.nonzero(keep)
    p=np.where(v[keep],raw[keep],np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter('error',RuntimeWarning)
        m=np.nanmedian(p,axis=2) if len(p) else np.empty((0,6))
    positive=np.median(m,axis=1)>=2
    t=np.log(.5+m[positive])
    diff=(6*t-t.sum(axis=1,keepdims=True))/5.
    idx=tuple(q[positive] for q in loc)
    total=n[idx].sum(axis=0)
    zero=(v[idx]&(raw[idx]==0)).sum(axis=(0,2))
    return dict(grid=(h//TILE,w//TILE),indices=idx,contrast=diff,count=total,zero=zero)


def metrics(data):
    x=data['contrast']
    if not len(x):raise ValueError('No retained tiles')
    return x.mean(axis=0),100*(x<0).mean(axis=0),100*data['zero']/data['count']


def rotate_test(data,anchor,seed,search=False,draws=8192):
    diff=data['contrast']
    if not len(diff):raise ValueError('No support')
    bins=np.zeros((data['grid'][0],6))
    np.add.at(bins,data['indices'][0],diff)
    if not np.allclose(bins.sum(axis=0),diff.sum(axis=0)):raise ValueError('Band mismatch')
    rng=np.random.default_rng(seed)
    rnd=np.zeros((draws,6))
    for row in bins:
        rnd+=row[(np.arange(6)[None,:]+rng.integers(0,6,(draws,1)))%6]
    obs=bins.sum(axis=0)[anchor]
    null=rnd.min(axis=1) if search else rnd[:,anchor]
    return dict(trials=draws,tail=float((1+np.sum(null<=obs+1.e-10))/(1+draws)),selected=bool(search))


def gate(n,minimal,reduction,negative,p):
    return bool(n>=100 and minimal and reduction>=10 and negative>60 and p<=.01)


def measure(mosaic,black,white,idx,meta,anchor):
    if meta['size'] and list(mosaic.shape[::-1])!=meta['size']:raise ValueError('Size mismatch')
    frame=dict(id=idx,model=meta['model'],height=mosaic.shape[0],width=mosaic.shape[1],
               black=black,white=white,top=meta['offset'])
    observations=[]
    bands=[]
    criteria=None
    for y,x,c in CFA:
        phases=(2*np.arange(6)+y+meta['offset'])%12
        for kind,axis,lag in [('h1',1,1),('h2',1,2),('v1',0,1)]:
            scores=residual(mosaic[y::2,x::2],black,white,axis,lag)
            contrasts,negative,equality=metrics(scores)
            reductions=100*(1-np.exp(contrasts))
            keep=len(scores['contrast'])
            for k,phase in enumerate(phases):
                observations.append(dict(id=idx,model=meta['model'],cfa=c,metric=kind,
                    phase=int(phase),n=keep,possible=math.prod(scores['grid']),
                    pixel_count=int(scores['count'][k]),exact_count=int(scores['zero'][k]),
                    exact_pct=round(equality[k],6),log_contrast=round(contrasts[k],9),
                    reduction_pct=round(reductions[k],6),negative_pct=round(negative[k],6)))
            if c!='B' or kind!='h1':continue
            for band in range(scores['grid'][0]):
                mask=scores['indices'][0]==band
                if not mask.any():continue
                total=scores['contrast'][mask].sum(axis=0)
                bands.append(dict(id=idx,band=band,n=int(mask.sum()),
                              **{'phase_'+str(p):round(float(v),10) for p,v in zip(phases,total)}))
            best=int(np.argmin(contrasts))
            search=idx==Z5[0] or idx in OTHER
            if idx==Z5[0]:anchor=int(phases[best])
            locked=best if search else int(np.flatnonzero(phases==anchor)[0])
            unique=bool(contrasts[locked]<np.delete(contrasts,locked).min())
            check=rotate_test(scores,locked,24613+idx,search)
            criteria=dict(id=idx,model=meta['model'],stage='discovery' if idx==Z5[0] else
                          'comparator' if idx in OTHER else 'held',
                          best=int(phases[best]),tested=int(phases[locked]),strict_minimum=unique,
                          retained=keep,candidate=math.prod(scores['grid']),
                          reduction_pct=round(float(reductions[locked]),6),
                          negative_pct=round(float(negative[locked]),6),**check,
                          passed=gate(keep,unique,reductions[locked],negative[locked],check['tail'])
                                 if idx in Z5 else '')
    return frame,observations,bands,criteria,anchor


def decode(path,digest):
    import rawpy
    with path.open('rb') as file:
        if hashlib.file_digest(file,'sha256').hexdigest()!=digest:
            raise ValueError('Wrong source digest: '+path.name)
    with rawpy.imread(str(path)) as raw:
        if (raw.sizes.top_margin or raw.sizes.left_margin or raw.raw_image.ndim!=2
            or raw.color_desc!=b'RGBG' or raw.raw_pattern.tolist()!=[[0,1],[3,2]]
            or len(set(raw.black_level_per_channel))!=1):
            raise ValueError('Unrecognized CFA, origin or black levels')
        return raw.raw_image.copy(),int(raw.black_level_per_channel[0]),int(raw.white_level)


def digest(path):
    return hashlib.sha256(path.read_text('utf8').replace('\r\n','\n').encode()).hexdigest()


def run(dirs,out):
    import rawpy
    if out.exists():raise FileExistsError(out)
    files=sources()
    frames,results,bands,tests=[],[],[],[]
    anchor=None
    for idx in Z5+OTHER:
        matches=[folder/f'{idx}.NEF' for folder in dirs if (folder/f'{idx}.NEF').is_file()]
        if len(matches)!=1:raise ValueError(f'Expected one source: {idx}')
        m,b,w=decode(matches[0],files[idx]['sha'])
        frame,tab,reg,checks,anchor=measure(m,b,w,idx,files[idx],anchor)
        if checks is None or len(tab)!=72:raise ValueError('Incomplete table')
        frames.append(frame)
        results.extend(tab)
        bands.extend(reg)
        tests.append(checks)
        print(checks,flush=True)
    out.mkdir(parents=True)
    for stem,items in [('files',frames),('phases',results),('bands',bands),('primary',tests)]:
        with (out/(stem+'.csv')).open('w',encoding='utf8',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=list(items[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(items)
    summary=dict(phase=anchor,passes=sum(r['passed'] for r in tests if r['id'] in Z5),
                 required=len(Z5),rawpy=rawpy.__version__,libraw=rawpy.libraw_version,numpy=np.__version__,
                 plan=digest(HERE/'protocol.json'),code=digest(Path(__file__)))
    (out/'result.json').write_text(json.dumps(summary,indent=2)+'\n','utf8',newline='\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',nargs='+',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    a=parser.parse_args()
    run(a.inputs,a.out)


if __name__=='__main__':main()
