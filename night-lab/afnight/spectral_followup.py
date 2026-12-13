"""Post hoc only. Rectangular spectrum, folded counts, brightness and spatial checks."""
import csv
import json
import numpy as np
from . import spectral as s

def table(root,name,rows):
    with (root/name).open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def select(root):
    shared=None
    values=[]
    for ident in s.CASES:
        meta=json.loads((root.parent/f"first/{ident}.json").read_text("utf8"))
        passed={(a["axis"],a["parity"],a["m"]) for a in meta["96"]["passed"]}
        shared=passed if shared is None else shared&passed
    for ident in s.CASES:
        for n in (96,120):
            with (root.parent/f"first/{ident}_{n}.csv").open(encoding="utf8") as f:
                for r in csv.DictReader(f):
                    if (r["axis"],r["parity"],96*int(r["m"])/n) in shared:
                        values.append({"case":ident,**r})
    table(root,"shared.csv",values)

def posthoc(root,paths):
    import rawpy
    select(root)
    spectrum=[]; fold=[]; tone=[]; blocks=[]
    every=json.loads(s.FIX.read_text("utf8"))["cases"]
    for ident in s.CASES:
        case=next(r for r in every if r["id"]==ident)
        assert case["reference"]["NEFCompression"]=="Lossless"
        src=paths[ident]
        if s.hashfile(src)!=case["archive_nef_sha256"]:
            raise ValueError(f"SHA-256 mismatch for {ident}")
        with rawpy.imread(str(src)) as raw:
            image=raw.raw_image_visible
            for parity in ("00","01","10","11"):
                y,x=map(int,parity)
                plane=image[y::2,x::2]
                n=96
                h,w=(v-16 for v in plane.shape)
                nt,nx=h//n,w//n
                tiles=plane[8:8+n*nt,8:8+n*nx].reshape(nt,n,nx,n).transpose(0,2,1,3)
                ok=((tiles>raw.black_level_per_channel[raw.raw_colors_visible[y,x]]+8)&(tiles<raw.white_level-16)).mean((2,3))>=.90
                assert np.all(ok)
                D=np.abs(np.diff(tiles.astype(float),axis=-1))
                log=np.log1p(D)
                pr=log.mean((1,3))
                abscissa=np.arange(n)-(n-1)/2
                detr=pr-pr.mean(axis=1,keepdims=True)-((pr@abscissa)/(abscissa@abscissa))[:,None]*abscissa
                for window,win in (("hann",np.hanning(n)),("rect",np.ones(n))):
                    for freq in (15,16,17,32,48):
                        # Direct complex sum independently of primary FFT implementation
                        phase=np.exp(-2j*np.pi*freq*(8+np.arange(n))/n)
                        c=(detr@(win*phase))/win.sum()
                        amp=abs(c.mean())*(1 if freq==48 else 2)
                        R=abs((c/np.maximum(abs(c),1e-12)).mean())
                        if window=="hann":
                            with (root.parent/f"first/{ident}_96.csv").open(encoding="utf8") as f:
                                prior=next(r for r in csv.DictReader(f) if r["axis"]=="row" and r["parity"]==parity and int(r["m"])==freq and r["method"]=="log")
                                assert abs(amp-float(prior["amplitude"]))<1e-10
                                assert abs(R-float(prior["R"]))<1e-10
                        spectrum.append(dict(case=ident,parity=parity,window=window,m=freq,amplitude=amp,R=R))
                for k in range(6):
                    shift=(k-8)%6
                    sample=D[:,:,shift::6,:]
                    val=tiles[:,:,shift::6,:]
                    fold.append(dict(case=ident,parity=parity,y_mod12=2*k+y,pairs=sample.size,
                           tie_n=int((sample==0).sum()),tie_rate=(sample==0).mean(),
                           logavg=log[:,:,shift::6,:].mean(),mean_dn=val.mean(),odd_fraction=(val%2).mean()))
                if parity!="11":
                    continue
                raw_phase=(8+np.arange(96))%6
                groups=(("row9",raw_phase==4),("other_B",raw_phase!=4))
                for metric,array in (("log",log),("tie",(D==0).astype(float))):
                    # One within-tile contrast per complete spatial tile.
                    contrast=np.subtract(*(array[:,:,mask,:].mean((2,3)) for _,mask in groups))
                    q=np.quantile(contrast,[.1,.5,.9])
                    blocks.append(dict(case=ident,metric=metric,tiles=contrast.size,
                         n_negative=int((contrast<0).sum()),n_positive=int((contrast>0).sum()),
                         q10=q[0],median=q[1],q90=q[2]))
                # Same fixed disjoint same-colour pixel pairs per class. Split by pair
                # mean in stored codes (black 1008). Descriptive only, conditional selection.
                for name,mask in groups:
                    a=tiles[:,:,mask,::2].astype(float)
                    b=tiles[:,:,mask,1::2].astype(float)
                    avg=(a+b)/2
                    magnitude=abs(a-b)
                    for lo,hi in [(0,1100),(1100,1300),(1300,1800),(1800,3000),(3000,16384),(0,16384)]:
                        sample=magnitude[(avg>=lo)&(avg<hi)]
                        tone.append(dict(case=ident,group=name,lo=lo,hi=hi,pairs=sample.size,
                            tie_n=int((sample==0).sum()),tie_rate=(sample==0).mean() if sample.size else None,
                            logavg=np.log1p(sample).mean() if sample.size else None))
    for name,rows in (("spectrum",spectrum),("fold",fold),("brightness",tone),("spatial",blocks)):
        table(root,name+".csv",rows)

