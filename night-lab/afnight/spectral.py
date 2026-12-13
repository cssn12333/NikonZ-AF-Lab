"""Same-colour phase audit of a fixed local NEF cohort. No image or network output."""
import csv, hashlib, json, os, sys
from pathlib import Path
import argparse

for key in "OMP_NUM_THREADS OPENBLAS_NUM_THREADS MKL_NUM_THREADS NUMEXPR_NUM_THREADS".split():
    os.environ[key]="1"
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"examples/spectral"
FROZEN=DATA/"frozen"
import numpy as np

CASES=(7745,7744,7746)
FIX=ROOT.parent/"af-lab/examples/z5/fixtures.json"
REFERENCES=ROOT/"examples/rows/refs.csv"
TRANSFER=(898,3582,4160,6885)
AXES=("row","column")
B=8191

def hashfile(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()

def jsondump(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False,ensure_ascii=False)+"\n","utf-8")

def series(plane,n,black,white,extras):
    ny,nx=((v-16)//n for v in plane.shape)
    tiles=plane[8:8+n*ny,8:8+n*nx].reshape(ny,n,nx,n).transpose(0,2,1,3)
    ok=(((tiles>black+8)&(tiles<white-16)).sum((2,3)) >= .90*n*n)
    info={"accepted":int(ok.sum()),"total":int(ok.size),"grid":[ny,nx]}
    scores={}
    for axis in AXES:
        roi,mask=(tiles,ok) if axis=="row" else (tiles.transpose(1,0,3,2),ok.T)
        d=np.abs(np.diff(roi.astype(np.float64),axis=-1))
        regular=np.log1p(d).mean(axis=-1)
        modes={"log":regular}
        if extras:
            modes.update(energy=(np.minimum(d,64)**2).mean(axis=-1),tie=(d==0).mean(axis=-1),
                         first=regular,second=regular)
        for method,profile in modes.items():
            use=mask.copy()
            if method=="first":
                use[:,use.shape[1]//2:]=False
            if method=="second":
                use[:,:use.shape[1]//2]=False
            counts=use.sum(axis=1)
            valid=counts>=3
            signals=(profile*use[:,:,None]).sum(axis=1)/np.maximum(counts[:,None],1)
            x=np.arange(n)-(n-1)/2
            signals-=signals.mean(axis=1,keepdims=True)
            signals-=(signals@x/(x@x))[:,None]*x
            win=np.hanning(n)
            coeff=np.fft.rfft(signals*win,axis=1)[:,3:]/win.sum()
            freq=np.arange(3,n//2+1)/n
            coeff*=np.exp(-2j*np.pi*8*freq)
            coeff[~valid]=0
            scores[(axis,method)]=(coeff,valid)
    return info,scores

def stats(planes,blacks,white,n,offsets,extras):
    inf,planescores={},{}
    for parity,a in planes.items():
        inf[parity],planescores[parity]=series(a,n,blacks[parity],white,extras)
    groups={}
    index={}
    for axis in AXES:
        for method in ("log","energy","tie","first","second") if extras else ("log",):
            for parity in planes:
                c,ok=planescores[parity][axis,method]
                k=int(ok.sum())
                unit=np.divide(c,abs(c),out=np.zeros_like(c),where=abs(c)>=1e-12)
                if method=="log" and n==96:
                    groups.setdefault(axis,[]).append(unit/np.sqrt(k) if k>=8 else np.zeros_like(unit))
                for i in range(c.shape[1]):
                    m=i+3
                    row=dict(axis=axis,parity=parity,m=m,n=n,period_px=2*n/m,method=method,K=k)
                    if k>=8:
                        shifted=c[:,i].sum()/k*(1 if m*2==n else 2)
                        phase=np.angle(shifted)
                        adjusted=phase-np.pi*m/n*offsets[axis]
                        row.update(T=float(abs(unit[:,i].sum())/np.sqrt(k)),
                            R=float(abs(unit[:,i].sum())/k),amplitude=float(abs(shifted)),
                            phase_visible_deg=float(np.degrees(phase)),
                            phase_crop_deg=float(np.degrees(np.angle(np.exp(1j*adjusted)))))
                    index[axis,parity,method,m]=row
    return inf,index,groups

def rank(index):
    return sorted((r for r in index.values() if r["method"]=="log" and "T" in r),key=lambda r:-r["T"])

def tail_max(index,groups,seed):
    rng=np.random.default_rng(seed)
    rotations=np.exp(-2j*np.pi*np.arange(96)[:,None]*np.arange(3,49)[None,:]/96)
    maxima=np.zeros(B)
    exceed={}
    for axis in AXES:
        z=np.asarray(groups[axis]).transpose(1,0,2)
        observed=abs(z.sum(axis=0))
        counts=np.zeros_like(observed,dtype="int32")
        shifts=rng.integers(0,96,size=(B,z.shape[0]))
        for i in range(0,B,256):
            r=rotations[shifts[i:i+256]]
            simulated=abs(np.einsum("bkm,kpm->bpm",r,z))
            counts+=(simulated>=observed[None]-1e-10).sum(axis=0)
            maxima[i:i+256]=np.maximum(maxima[i:i+256],simulated.max(axis=(1,2)))
        exceed[axis]=counts
    for r in rank(index):
        r["p_max"]=float((1+(maxima>=r["T"]-1e-10).sum())/(B+1))
        r["p_cell"]=float((1+exceed[r["axis"]][int(r["parity"],2),r["m"]-3])/(B+1))
    return {str(p):float(np.quantile(maxima,p)) for p in (0,.5,.95,.99,1)}

def synthetic(out):
    size=(13*96+16,14*96+16)
    gen=np.random.default_rng(710)
    noise={f"{i:02b}":gen.standard_normal(size) for i in range(4)}
    answers=[]
    for code in (0,1):
        planes={p:np.rint(2048+24*v) for p,v in noise.items()}
        if code:
            planes["00"]=np.rint(2048+24*noise["00"]*
                (1+.2*np.cos(2*np.pi*13*np.arange(size[0])[:,None]/96)))
        inf,index,groups=stats(planes,dict.fromkeys(planes,512),16383,96,dict.fromkeys(AXES,0),False)
        null=tail_max(index,groups,930000+code)
        top=rank(index)[0]
        target=index["row","00","log",13]
        answers.append({"injected":bool(code),"best":top,"target":target,"null":null})
        savecsv(out/("positive.csv" if code else "negative.csv"),index)
        if code and not (top==target and top["p_max"]<=.01):
            raise RuntimeError("Synthetic detector failed")
    jsondump(out/"controls.json",answers)
    return answers

def savecsv(path,index):
    fields="axis parity m n period_px method K T R amplitude phase_visible_deg phase_crop_deg p_max p_cell".split()
    with path.open("w",encoding="utf8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=fields)
        writer.writeheader()
        writer.writerows(index.values())

def analyze(case,path,out):
    import rawpy
    ident=case["id"]
    if rawpy.__version__!="0.28.0":
        raise ValueError("Reproduction requires rawpy 0.28.0")
    with rawpy.imread(str(path)) as raw:
        image=raw.raw_image_visible
        if raw.raw_pattern is None or raw.raw_pattern.shape!=(2,2) or image.ndim!=2:
            raise ValueError(f"Unsupported mosaic for {ident}")
        colors=raw.raw_colors_visible[:2,:2].copy()
        desc=raw.color_desc.decode("ascii")
        planes={f"{i}{j}":image[i::2,j::2] for i in range(2) for j in range(2)}
        blacks={key:int(raw.black_level_per_channel[colors[int(key[0]),int(key[1])]]) for key in planes}
        white=int(raw.white_level)
        crop=case.get("crop_hi_speed")
        meta={"id":ident,"sha256":case["archive_nef_sha256"],"visible_yx":list(image.shape),
              "color":{key:desc[colors[int(key[0]),int(key[1])]] for key in planes},
              "black":blacks,"white":white,"crop_hi_speed":crop,
              "margins_top_left":[int(raw.sizes.top_margin),int(raw.sizes.left_margin)]}
        offsets={"row":crop[6],"column":crop[5]} if crop else dict.fromkeys(AXES,0)
        for n in (96,120):
            inf,index,groups=stats(planes,blacks,white,n,offsets,n==96)
            if not crop:
                for r in index.values():
                    r.pop("phase_crop_deg",None)
            result={"tiles":inf}
            if n==96:
                result["null_max"]=tail_max(index,groups,930000+ident)
                result["tested"]=len(rank(index))
                result["passed"]=[r for r in rank(index) if r["p_max"]<=.01]
            result["top"]=next(iter(rank(index)),None)
            if ident in TRANSFER:
                result["target"]=[r for (axis,parity,method,m),r in index.items()
                                  if (axis,parity,m)==("row","01",n//6)]
                result["top_green"]=next((r for r in rank(index) if meta["color"][r["parity"]]=="G"),None)
            meta[str(n)]=result
            savecsv(out/f"{ident}_{n}.csv",index)
    jsondump(out/f"{ident}.json",meta)
    return meta

def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def verify(path,expected):
    if hashfile(path)!=expected.lower():
        raise ValueError(f"SHA-256 mismatch: {path.name}")


def core(path):
    text=path.read_text("utf8")
    return text[text.index("def series("):text.index("def analyze(")]


def anchor():
    path=DATA/"first/7745.json"
    verify(path,read(FROZEN/"replication-freeze.json")["anchor"])
    top=read(path)["96"]["top"]
    if (top["axis"],top["parity"],top["m"])!=("row","01",16):
        raise ValueError("Unexpected discovery coordinate")
    return top["phase_visible_deg"]


def decision(target,colour,phase):
    """Single fixed target. No rephasing to improve the apparent agreement."""
    if colour!="G" or target.get("K",0)<8 or "p_max" not in target:
        return None,"unassessable"
    delta=abs((target["phase_visible_deg"]-phase+180)%360-180)
    if target["p_max"]>.01:
        return delta,"below_evidence_threshold"
    return delta,"phase_mismatch" if delta>15 else "match"


def transfer_summary(records):
    phase=anchor()
    result=[]
    if [r["id"] for r in records]!=list(TRANSFER):
        raise ValueError("The replication requires all four fixed references")
    for r in records:
        target=next(t for t in r["96"]["target"] if t["method"]=="log")
        colour=r["color"]["01"]
        delta,status=decision(target,colour,phase)
        result.append({"id":r["id"],"model":r["model"],"colour":colour,"outcome":status,
                       "delta_deg":delta,"target":target,"top_green":r["96"]["top_green"]})
    count=sum(x["outcome"]=="match" for x in result)
    return {"anchor_deg":phase,"tolerance_deg":15,"p_max_limit":.01,
            "matches":count,"total":len(records),"all_match":count==len(records),"cases":result}


def frozen_check():
    old=read(FROZEN/"freeze.json")
    rep=read(FROZEN/"replication-freeze.json")
    verify(FROZEN/"plan.md",old["plan"])
    verify(FROZEN/"replication-plan.md",rep["plan"])
    snap=FROZEN/"spectral.py.txt"
    verify(snap,rep["original_script"])
    verify(snap,read(FROZEN/"codefreeze.json")["script"])
    verify(DATA/"first/controls.json",read(FROZEN/"codefreeze.json")["synthetic"])
    if core(snap)!=core(Path(__file__)):
        raise ValueError("Numerical core differs from the frozen version")
    anchor()


def verify_bundle():
    frozen_check()
    manifest=read(DATA/"sha256.json")
    for rel,expected in manifest.items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Invalid relative path in digest list")
        verify(ROOT/rel,expected)
    records=[read(DATA/f"replication/{i}.json") for i in TRANSFER]
    if transfer_summary(records)!=read(DATA/"replication/summary.json"):
        raise ValueError("Replication summary disagrees with the four measurements")
    return len(manifest)


def catalogue(cohort):
    cases={}
    if cohort in ("all","z5ii"):
        verify(FIX,read(FROZEN/"freeze.json")["fixture"])
        available={r["id"]:r for r in read(FIX)["cases"] if r["reference"]["NEFCompression"]=="Lossless"}
        if set(available)!=set(CASES):
            raise ValueError("Unexpected Z5II sample")
        cases.update((i,available[i]) for i in CASES)
    if cohort in ("all","controls"):
        verify(REFERENCES,read(FROZEN/"replication-freeze.json")["reference_manifest"])
        with REFERENCES.open(encoding="utf-8-sig",newline="") as f:
            refs={int(r["id"]):{**r,"id":int(r["id"])} for r in csv.DictReader(f)}
        if set(refs)!=set(TRANSFER):
            raise ValueError("Unexpected reference sample")
        cases.update((i,refs[i]) for i in TRANSFER)
    return cases


def inputs(cases,folders):
    """Search exact basenames non-recursively. Verify every input before decoding."""
    paths={}
    for ident,case in cases.items():
        found={p.resolve() for d in folders for ext in ("NEF","nef")
               if (p:=d/f"{ident}.{ext}").is_file()}
        if len(found)!=1:
            raise ValueError(f"Expected one {ident}.NEF, found {len(found)}")
        path=found.pop()
        verify(path,case["archive_nef_sha256"])
        paths[ident]=path
    return paths


def run(args):
    if args.verify:
        print(f"Verified {verify_bundle()} SHA-256 entries and the four reference outcomes")
        return
    if args.out is None:
        raise ValueError("A new output directory is required")
    frozen_check()
    if args.demo:
        args.out.mkdir(parents=True,exist_ok=False)
        results=synthetic(args.out)
        print("Synthetic control maxima, adjusted tail fractions:",*[r["best"]["p_max"] for r in results])
        return
    cases=catalogue(args.cohort)
    paths=inputs(cases,args.input)
    import rawpy
    if rawpy.__version__!="0.28.0":
        raise ValueError("Reproduction requires rawpy 0.28.0")
    args.out.mkdir(parents=True,exist_ok=False)
    info={"python":sys.version,"rawpy":rawpy.__version__,"libraw":rawpy.libraw_version,
          "numpy":np.__version__,"OMP_NUM_THREADS":os.environ["OMP_NUM_THREADS"]}
    adapter=hashfile(Path(__file__))
    if args.cohort in ("all","z5ii"):
        from .spectral_followup import posthoc
        first=args.out/"first"
        first.mkdir()
        synthetic(first)
        # Keep the archived provenance fields; run.json identifies the active adapter.
        jsondump(first/"versions.json",{**info,"plan":read(FROZEN/"freeze.json")["plan"],
                                         "code":hashfile(FROZEN/"spectral.py.txt")})
        for i in CASES:
            meta=analyze(cases[i],paths[i],first)
            print(i,"cells passing primary threshold",len(meta["96"]["passed"]))
        follow=args.out/"follow"
        follow.mkdir()
        posthoc(follow,paths)
    if args.cohort in ("all","controls"):
        dest=args.out/"replication"
        dest.mkdir()
        synthetic(dest)
        records=[]
        for i in TRANSFER:
            record=analyze(cases[i],paths[i],dest)
            record["model"]=cases[i]["model"]
            jsondump(dest/f"{i}.json",record)
            records.append(record)
        summary=transfer_summary(records)
        jsondump(dest/"summary.json",summary)
        for row in summary["cases"]:
            print(row["id"],row["model"],row["outcome"])
    files={p.relative_to(args.out).as_posix():hashfile(p) for p in sorted(args.out.rglob("*")) if p.is_file()}
    jsondump(args.out/"run.json",{**info,"adapter_sha256":adapter,"cohort":args.cohort,
                                  "input_sha256":{str(i):case["archive_nef_sha256"] for i,case in cases.items()},
                                  "files":files})


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify",action="store_true",help="verify the bundled numerical records without images")
    mode.add_argument("--demo",action="store_true",help="run image-free synthetic checks")
    mode.add_argument("--input",type=Path,action="append",metavar="DIR",help="directory of ID.NEF files, repeatable")
    parser.add_argument("--cohort",choices=("all","z5ii","controls"),default="all")
    parser.add_argument("--out",type=Path,help="new result directory")
    args=parser.parse_args(argv)
    try:
        run(args)
    except (ValueError,OSError,ImportError,RuntimeError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()

