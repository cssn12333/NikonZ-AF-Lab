"""Independent RAW row tests, 12-pixel frequency check, and optional dnglab comparison."""
from pathlib import Path
import argparse, csv, hashlib, json, math, os, struct, subprocess
import numpy as np
import rawpy

LAB=Path(__file__).resolve().parents[3]
ex=LAB/'night-lab/examples'
def read(path):
    with (ex/path).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))

fn='7746.NEF'
def fresh_check():
    p=args.raw/fn
    blob=p.read_bytes()
    assert hashlib.sha256(blob).hexdigest()=='ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8'
    # Independently locate the main strip in one known Nikon TIFF. Print no identity metadata.
    order='>' if blob[:2]==b'MM' else '<'
    def u(t,at):return struct.unpack_from(order+t,blob,at)
    def field(table,tag):
        pos=table+2
        for i in range(u('H',table)[0]):
            k,kind,count,addr=u('HHII',pos)
            if k==tag:
                ty={3:'H',4:'I'}[kind]
                return u(str(count)+ty,pos+8 if count*struct.calcsize(ty)<=4 else addr)
            pos+=12
        raise KeyError(tag)
    (target,)=[x for x in field(u('I',4)[0],330) if field(x,259)==(34713,) and field(x,258)==(14,)]
    at,=field(target,273)
    seed=int.from_bytes(blob[at:at+3],'big')
    with rawpy.imread(str(p)) as r:
        a=r.raw_image.copy()
    b=subprocess.check_output([str(args.dnglab.resolve(strict=True)),'analyze','--raw-pixel',p],env=dict(os.environ,RAYON_NUM_THREADS='1'))
    header,body=b.split(b'\n',1)
    assert header==b'P5 4000 2672 65535'
    native=np.frombuffer(body,dtype='>u2')
    delta=a.ravel().astype('int32')-native
    def one_flip(start):
        # Direct literal recurrence, no exponentiation, no precomputed threshold.
        def values():
            s=start
            for _ in range(a.size):
                yield (s&2047)
                s=15700*(s&65535)+(s>>16)
        stream=np.fromiter(values(),count=a.size,dtype='int32')
        v=a.ravel().astype(np.int32)
        span=np.minimum(v+1,16383)-np.maximum(v-1,0)
        offset=(span+2)//4
        estimate=v-offset+((span*stream+1024)>>12)
        return int((estimate!=native).sum())
    results=(a.size,int((delta==0).sum()),int((delta==1).sum()),int((abs(delta)>1).sum()),one_flip(seed),one_flip(seed^1))
    print('direct dither',results,flush=True)
    assert results==(10688000,2671874,8016126,0,0,4006195)
def crosscheck():
    cases=json.loads((LAB/'af-lab/examples/z5/fixtures.json').read_text('utf8'))['cases']
    lock={str(r['id'])+'.NEF':r['archive_nef_sha256'] for r in cases if r['reference']['NEFCompression']=='Lossless'}
    assert len(lock)==3
    if args.extra:
        lock.update({r['file']:r['sha256'] for r in read('rows/checked.csv')})
        assert len(set(lock.values()))==7
    corrected={r["file"]:r for r in read("row-ties/primary.csv")+read("row-ties/holdout.csv")}
    for name,digest in lock.items():
        p=next((d/name for d in [args.raw,*args.extra] if (d/name).is_file()),None)
        if p is None:raise SystemExit(f"Missing file: {name}")
        assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
        with rawpy.imread(str(p)) as r:
            assert r.raw_pattern.tolist()==[[0,1],[3,2]]
            B=r.raw_image[1::2,1::2].astype('int32')
            G=r.raw_image_visible[0::2,1::2].astype('int32')
            black=r.black_level_per_channel[2];white=r.white_level
        l=[]
        exact=[]
        for j in range(24,len(B)-71,48):
            for i in range(24,B.shape[1]-71,48):
                a,b,c=(B[j:j+48,i+off:i+off+48] for off in (-1,0,1))
                ok=(np.minimum(np.minimum(a,b),c)>black+32)&(np.maximum(np.maximum(a,b),c)<white*.95)
                z=np.abs(2*b-a-c)
                d=[z[k::6][ok[k::6]] for k in range(6)]
                if min(map(len,d))<192: continue
                med=np.array([np.median(g) for g in d])
                if np.median(med)<2: continue
                # Twice each median plus one is an exact positive integer.
                v=[int(x) for x in 2*med+1]
                exact.append(v[4]**5-math.prod(a for j,a in enumerate(v) if j!=4))
                l.append(np.log(med+.5))
        l=np.array(l)
        per=l[:,4]-l[:,[0,1,2,3,5]].mean(axis=1)
        value=round(100*(1-np.exp(per.mean())),6)
        print(name, 'blocks and reduction',len(l),value,'direct-vs-7',round(100*(1-np.exp((l[:,4]-l[:,3]).mean())),4),flush=True)
        record=next(r for r in read('rows/primary.csv')+read('rows/holdout.csv') if r.get('file',r['id']+'.NEF')==name)
        assert int(record['retained'])==len(l) and value==float(record['reduction_pct'])
        assert int(record['best'])==1+2*np.argmin(l.mean(axis=0))
        strict=sum(v<0 for v in exact)
        ties=sum(v==0 for v in exact)
        ref=corrected[name]
        assert (len(l),strict,ties)==tuple(int(ref[k]) for k in ("n","strict","ties"))
        assert abs(float(ref["strict_pct"])-100*strict/len(l))<1e-6
        print(name,"strict",strict,"ties",ties,"original negatives",ref["original"],flush=True)
        if name[0].isdigit(): spectral(B,G,name[:-4])
def spectral(B,G,key):
    ties=np.zeros(6,dtype='int64')
    bands=[]; yy=np.arange(96)
    nn=0; better=0
    for j in range(8,len(B)-103,96):
        avg=[]
        for i in range(8,B.shape[1]-103,96):
            b=B[j:j+96,i:i+96]
            d=abs(np.diff(b))
            y=(2*(j+yy)+1)%12
            ties+=np.bincount((y-1)//2,weights=(d==0).sum(axis=1),minlength=6).astype('int64')
            better+=int(np.log1p(d[y==9]).mean()<np.log1p(d[y!=9]).mean())
            avg.append(np.log1p(abs(np.diff(G[j:j+96,i:i+96]))).mean(axis=1))
            nn+=1
        z=np.mean(avg,axis=0)
        detr=z-np.polyval(np.polyfit(yy,z,1),yy)
        hann=(1-np.cos(2*np.pi*yy/95))/2
        bands.append(np.sum(detr*hann*np.exp(-2j*np.pi*(yy+j)/6)))
    b=np.array(bands)
    R=abs(np.mean(b/abs(b)))
    angle=float(np.angle(b.sum(),deg=True))
    print(key,'spectral',nn,better,ties[4],sum(ties)-ties[4],nn*16*95,round(R,5),round(angle,6),flush=True)
    target=next(r for r in read('spectral/first/'+key+'_96.csv') if r['axis']=='row' and r['parity']=='01' and r['m']=='16' and r['method']=='log')
    assert abs(float(target['R'])-R)<1e-9 and abs(float(target['phase_visible_deg'])-angle)<1e-9
    fold=[r for r in read('spectral/follow/fold.csv') if r['case']==key and r['parity']=='11']
    assert len(fold)==6
    for row in fold:
        assert int(row['pairs'])==nn*16*95 and int(row['tie_n'])==ties[int(row['y_mod12'])//2]
    assert int(next(r for r in read('spectral/follow/spatial.csv') if r['case']==key and r['metric']=='log')['n_negative'])==better
if __name__=='__main__':
    if not __debug__:raise RuntimeError("Do not disable assertions")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw",type=Path,help="Directory with 7744.NEF, 7745.NEF, 7746.NEF")
    parser.add_argument("--extra",action="append",type=Path,default=[],
                        help="Also test four review samples. Repeat for separate folders.")
    parser.add_argument("--dnglab",type=Path,help="Optional path to trusted dnglab 0.8.0 executable")
    args=parser.parse_args()
    if args.dnglab:fresh_check()
    crosscheck()
