"""按冻结设计生成配对数据、核对试验分母并输出汇总表。"""
from __future__ import annotations
import argparse
import csv
from collections import defaultdict, Counter
import hashlib
import json
import os
from pathlib import Path
import sys

for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS",
            "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[var] = "1"

import numpy as np
import scipy
from .orient import CFG, PLAN, LABEL, PHASES, clean, draws, observe

FILE = Path(__file__).resolve()
INTS = "block angle phase".split()
FLOATS = "truth raw candidate peak margin".split()
COLUMNS = ("block","scope","truth","model","condition","texture","axis","angle","sampling","phase",
           "raw","candidate","reason","bins","peak","margin")


def hashes():
    files = [PLAN, FILE, FILE.with_name("orient.py")]
    return {f.name:hashlib.sha256(f.read_text("utf8").encode()).hexdigest() for f in files}


def angles(axis, normal):
    return normal if axis == "x" else 90-normal


def cls(value):
    return 2 if value is None else 1 if value > .1 else -1 if value < -.1 else 0


def simulate():
    for block in range(CFG["blocks"]):
        for scope, d, noise in draws(block):
            for axis in CFG["axis"]:
                for deg in CFG["normal_degrees"]:
                    for texture in CFG["texture"]:
                        for cond,(sigma,sd) in CFG["condition"].items():
                            half = (scope!="weak" and cond=="base" and texture in ("edge","repeat"))
                            orders = [0] if not half else ([0,32,64] if block < 2 else [0,32])
                            for order in orders:
                                model = {0:"point",32:"half",64:"check64"}[order]
                                img = clean(deg,axis,texture,sigma,d,order) + noise*sd
                                values = observe(img,axis)
                                for i,sampling in enumerate(CFG["sampling"]):
                                    for j in range(len(PHASES)):
                                        raw,candidate,code,bins,peak,margin = values[i,j]
                                        yield (block,scope,d,model,cond,texture,axis,deg,sampling,j,
                                               float(raw),float(candidate),LABEL[int(code)],int(bins),
                                               float(peak),float(margin))


def statistics(values):
    counts = Counter()
    err = []
    for value,truth,reason in values:
        counts["n"] += 1
        if value is None:
            counts["reject"] += 1
            counts[reason] += 1
            continue
        e = abs(value-truth)
        err.append(e)
        counts["hit"] += int(e<=.25)
        sign = cls(value)
        if sign == 0:
            counts["center"] += 1
        elif sign*truth > 0:
            counts["correct_sign"] += 1
        elif truth == 0:
            counts["false_zero"] += 1
        else:
            counts["opposite"] += 1
    keys = ("n","hit","correct_sign","opposite","center","false_zero","reject",*LABEL[1:])
    out = {k:counts[k] for k in keys}
    n = out["n"]
    assert n == sum(out[k] for k in ("correct_sign","opposite","center","false_zero","reject"))
    assert out["reject"] == sum(out[k] for k in LABEL[1:])
    for k in keys[1:7]:
        out[k+"_pct"] = round(100*out[k]/n,4)
    out["accepted_n"] = len(err)
    out["med_abs"] = round(float(np.median(err)),5) if err else None
    out["p90_abs"] = round(float(np.quantile(err,.9)),5) if err else None
    return out


def changes(series):
    both = switch = opposite = spread = 0
    for values in series:
        signs = {cls(x) for x in values}
        switch += int(len(signs)>1)
        if 2 not in signs:
            both += 1
            opposite += int(1 in signs and -1 in signs)
            spread += int(max(values)-min(values) > .5+1e-10)
    return dict(n=len(series),class_change=switch,change_pct=round(100*switch/len(series),4),
                all_accepted=both,flipped=opposite,span_gt_half=spread,
                flip_accepted_pct=round(100*opposite/both,4) if both else None,
                span_accepted_pct=round(100*spread/both,4) if both else None)


def contrasts(groups):
    designs = [
        ("normal_minus_tangent",("point","edge",0,"full"),("point","edge",90,"full")),
        ("broken_minus_repeat",("point","broken",0,"full"),("point","repeat",0,"full")),
        ("even_minus_full",("point","bars",0,"even"),("point","bars",0,"full")),
        ("half_minus_point",("half","edge",0,"full"),("point","edge",0,"full"))]
    ix = np.random.default_rng(502313).integers(CFG["blocks"],size=(4096,CFG["blocks"]))
    rows=[]
    for name,first,second in designs:
        diffs=[]
        for block in range(CFG["blocks"]):
            a,b = groups[first,block],groups[second,block]
            if len(a)!=16 or a.keys()!=b.keys():
                raise ValueError("配对结构改变")
            diffs.append(np.mean([int(a[k])-int(b[k]) for k in a])*100)
        lo,hi=np.quantile(np.asarray(diffs)[ix].mean(axis=1),[.025,.975])
        rows.append(dict(contrast=name,blocks=len(diffs),pairs=len(diffs)*16,
                         delta_pp=round(float(np.mean(diffs)),4),
                         lower_pp=round(float(lo),4),upper_pp=round(float(hi),4)))
    return rows


def write(path,rows):
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def tabulate(source, dest):
    stamp = json.loads((source/"frozen.json").read_text("utf8"))
    if stamp["hashes"]!=hashes():
        raise ValueError("源代码或设计已修改，请另建目录。")
    totals,paired,grid,axial = (defaultdict(list) for _ in range(4))
    phases,origins,pairs = (defaultdict(dict) for _ in range(3))
    count = Counter()
    signed = {}
    compare = Counter()
    checked = set()
    n = 0
    with (source/"trials.csv").open(encoding="utf8",newline="") as stream:
        for item in csv.DictReader(stream):
            n += 1
            b,deg,phase = [int(item[k]) for k in INTS]
            truth,raw,candidate,peak,margin = [float(item[k]) for k in FLOATS]
            model,cond,tex,axis,sampling,scope,reason = [item[k] for k in
                ("model","condition","texture","axis","sampling","scope","reason")]
            normal = angles(axis,deg)
            key = (b,scope,np.sign(truth),cond,tex,axis,deg,sampling,phase)
            if (key,model) in checked or reason not in LABEL:
                raise ValueError("重复试次或未知拒判原因")
            checked.add((key,model))
            count[model] += 1
            value = candidate if reason=="ok" else None
            if model=="half" and b<2:
                signed[key] = (value,raw,reason)
            if model=="check64":
                prev,u,r = signed.pop(key)
                compare["n"]+=1
                compare["decision"]+=int(cls(prev)!=cls(value))
                compare["reason"]+=int(r!=reason)
                compare["estimate"]+=int(prev!=value)
                compare["raw"]+=int(u!=raw)
                continue
            group = model,cond,tex,normal,scope
            for name,result in (("raw",raw),("guard",value)):
                datum = (result,truth,reason)
                totals[group+(sampling,name)].append(datum)
                if scope=="strong" and cond=="base" and sampling=="full":
                    axial[group+(axis,name)].append(datum)
                if scope=="strong" and cond=="base" and model=="point":
                    phases[(tex,normal,sampling,name),(b,axis,truth)][phase] = result
                    if sampling!="full":
                        origins[(tex,normal,"even_odd",name),(b,axis,truth,phase)][sampling] = result
            if scope=="strong" and cond=="base":
                pairs[(model,tex,normal,sampling),b][axis,truth,phase] = value is not None and abs(value-truth)<=.25
    if signed or count!=Counter(point=172800,half=17280,check64=1440):
        raise ValueError(f"请求数不符 {count}")
    main = ("model","condition","texture","relative_deg","scope")
    out = []
    for k,v in sorted(totals.items()):
        if len(v)!=(192 if k[4]=="zero" else 384):
            raise ValueError("分组不完整")
        out.append(dict(zip((*main,"sampling","method"),k),**statistics(v)))
    axis_rows=[dict(zip((*main,"axis","method"),k),**statistics(v)) for k,v in sorted(axial.items())]
    for (k,_),sets in [*phases.items(), *origins.items()]:
        if len(sets)!=(2 if k[2]=="even_odd" else 4):
            raise ValueError("相位组不完整")
        grid[k].append(list(sets.values()))
    stability=[dict(zip(("texture","relative_deg","comparison","method"),k),**changes(v))
               for k,v in sorted(grid.items())]
    result=dict(experiment=CFG["id"],synthetic=True,blocks=CFG["blocks"],requests=dict(count),
                paired_images=dict(point=count["point"]//3,half=count["half"]//3),
                sensitivity=dict(compare),contrasts=contrasts(pairs))
    dest.mkdir(parents=True, exist_ok=False)
    for name,rows in (("summary",out),("axis",axis_rows),("stability",stability),("contrasts",result["contrasts"])):
        write(dest/(name+".csv"),rows)
    (dest/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    (dest/"frozen.json").write_bytes((source/"frozen.json").read_bytes())
    return result


def run(source):
    source.mkdir(parents=True,exist_ok=False)
    stamp=dict(hashes=hashes(), python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__)
    (source/"frozen.json").write_text(json.dumps(stamp,indent=2)+"\n",encoding="utf8",newline="\n")
    temp = source/"trials.part"
    with temp.open("x",encoding="utf8",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for row in simulate():
            writer.writerow(row)
    if hashes()!=stamp["hashes"]:
        raise RuntimeError("运行中修改了协议或解释代码")
    temp.rename(source/"trials.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--recount", action="store_true", help="复用已生成的逐项记录")
    args=parser.parse_args()
    if not args.recount:
        run(args.run)
    print(json.dumps(tabulate(args.run,args.out), indent=2))


if __name__ == "__main__":
    main()
