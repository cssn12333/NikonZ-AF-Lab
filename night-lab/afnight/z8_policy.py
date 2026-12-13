"""Replay causal first-alert review policies. No image access or file selection."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from . import z8_prediction_data as d

BUNDLE=Path(__file__).resolve().parents[1]/"examples"/"z8-policy"
PLAN_SHA="2c73ccdcfa5d839c35d483e9bad3f9f442491981d4b636f6693822c2cab0d869"
MODELS=("history","phase","full")
FLAGS=(*MODELS,"up10")
KEYS=("split","group","burst","t")
OUTCOMES=("pair","triple","drop","ge","valley","peak","same_box","up","returned")
FIELDS=KEYS+FLAGS+OUTCOMES


def digest(path):
    return hashlib.sha256(path.read_text(encoding="utf8").encode()).hexdigest()


def prefix_rows(records):
    # Features are constructed for every readable origin, including the final row.
    xs=d.features_by_time(records)
    for t,x in enumerate(xs):
        if x is not None:
            up=bool(t and xs[t-1] is not None and d.code(records[t])-d.code(records[t-1])>=10)
            yield dict(group=records[t]["group_id"],burst=records[t]["burst_id"],t=t,x=x,up10=int(up))


def labels(rows,t):
    """Only the evaluation stage may see b and c. Missing labels stay blank."""
    a=rows[t]
    out=dict.fromkeys(OUTCOMES,None)
    out.update(pair=0,triple=0)
    if t+1>=len(rows) or not d.measured(rows[t+1]):
        return out
    b=rows[t+1]
    x,y=d.score(a),d.score(b)
    out.update(pair=1,drop=int(2*y<=x),ge=int(y>=x))
    if t+2>=len(rows) or not d.measured(rows[t+2]):
        return out
    c=rows[t+2]
    z=d.score(c)
    step=d.code(b)-d.code(a)
    same=all(a[k] and a[k]==b[k]==c[k] for k in d.BOX)
    out.update(triple=1,valley=int(2*y<=x and 5*z>=4*x),peak=int(y>max(x,z)),
               same_box=int(same),up=int(step>=10),
               returned=int(step>=10 and 2*abs(d.code(c)-d.code(a))<=step))
    return out


def forecast(prefix,edges,split):
    """Fit on other bursts only. Test prefix records carry no outcome or suffix."""
    from . import z8_prediction_fit as fit
    x,y,burst,group=d.arrays(edges,"drop20")
    targets=np.asarray([r["x"] for r in prefix])
    names=np.asarray([r["burst"] for r in prefix])
    result={}
    for train,test in fit.folds(burst,group,split):
        ids=np.flatnonzero(np.isin(names,burst[test]))
        if np.intersect1d(names[ids],burst[train]).size or any(i in result for i in ids):
            raise ValueError("趟次泄漏或重复预测")
        flags={}
        for model in MODELS:
            col=fit.COLUMNS[model]
            _,flags[model]=fit.fit_one(x[np.ix_(train,col)],y[train],targets[np.ix_(ids,col)],10.)
        for j,i in enumerate(ids):
            item={k:v for k,v in prefix[i].items() if k!="x"}
            result[i]=dict(split=split,**item,**{k:int(v[j]) for k,v in flags.items()})
    want={i for i,r in enumerate(prefix) if split=="group" or r["burst"]>="B19"}
    if result.keys()!=want:
        raise ValueError("缺少预测")
    return [result[i] for i in sorted(result)]


def rebuild(folder):
    d.frozen()
    edges,audit=d.read(folder)
    source,bursts=d.pinned(folder)
    prefix=[p for b in bursts if "B06"<=b["burst_id"]<="B30"
            for p in prefix_rows(source[b["burst_id"]])]
    if len(prefix)!=audit["recorded"]:
        raise ValueError("可预测前缀未全部覆盖")
    predictions=[r for split in ("group","forward") for r in forecast(prefix,edges,split)]
    return [{**r,**labels(source[r["burst"]],r["t"])} for r in predictions]


def prior(rows):
    """Neighbourhood from current and past keys only. No wrap across a gap."""
    return np.array([False]+[a["burst"]==b["burst"] and a["t"]+1==b["t"]
                             for a,b in zip(rows,rows[1:])],bool)


def lag(v,prev):
    old=np.zeros_like(v)
    old[...,1:]=v[...,:-1]&prev[1:]
    return old


def decisions(rows):
    prev=prior(rows)
    result={"none":np.zeros(len(rows),bool)}
    for model in FLAGS:
        flag=np.array([r[model] for r in rows],bool)
        result[model+"_onset"]=flag&~lag(flag,prev)
    chosen=result["phase_onset"]
    first=np.zeros(len(rows),bool)
    seen=set()
    for i,row in enumerate(rows):
        if chosen[i] and row["burst"] not in seen:
            first[i]=True
            seen.add(row["burst"])
    result["phase_first_burst"]=first
    result["late"]=lag(chosen,prev)
    if any((v&lag(v,prev)).any() for v in result.values()):
        raise ValueError("相邻候选均被暂缓")
    return result


def ratio(a,b,scale=1):
    return round(scale*int(a)/int(b),8) if b else None


def counts(data,pick,scope):
    a=scope&pick
    pair=data["pair"]; triple=data["triple"]
    def n(condition):
        return int((a&condition).sum())
    triples=int((scope&triple).sum())
    pairs=n(pair); checked=n(triple)
    v,p=n(data["valley"]),n(data["peak"])
    updrop=triple&data["drop"]&data["up"]
    return dict(origins=int(scope.sum()),pairs=int((scope&pair).sum()),triples=triples,
                proposed=int(a.sum()),no_candidate=n(~pair),actions=pairs,
                drops=n(data["drop"]),non_drop=pairs-n(data["drop"]),ge=n(data["ge"]),
                no_second=pairs-checked,checked=checked,drop_checked=n(triple&data["drop"]),
                V=v,P=p,V_rate=ratio(v,checked),P_rate=ratio(p,checked),
                U1=v-p,U5=v-5*p,U1_100=ratio(v-p,triples,100),U5_100=ratio(v-5*p,triples,100),
                up10=n(triple&data["up"]),up_drop=n(updrop),up_V=n(updrop&data["valley"]),
                up_return=n(updrop&data["returned"]),up_both=n(updrop&data["returned"]&data["valley"]))


def placebo(rows,data):
    # Bernoulli draws are unrelated to present/future test observations, including alert prevalence.
    flags=np.random.default_rng(412860).random((499,len(rows)))<.20
    choose=flags&~lag(flags,prior(rows))
    totals={k:(choose&data[k]).sum(axis=1) for k in ("pair","triple","valley","peak")}
    draws=[]
    for i in range(len(flags)):
        v,p=int(totals["valley"][i]),int(totals["peak"][i])
        draws.append(dict(draw=i,actions=int(totals["pair"][i]),checked=int(totals["triple"][i]),
                          V=v,P=p,V_rate=ratio(v,totals["triple"][i]),
                          U1_100=ratio(v-p,data["triple"].sum(),100)))
    return draws


def write(path,rows,fields=None):
    with path.open("w",encoding="utf8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields or list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def signals(path):
    with path.open(encoding="utf8",newline="") as f:
        reader=csv.DictReader(f)
        if tuple(reader.fieldnames)!=FIELDS:
            raise ValueError("列名不匹配")
        return [{k:(v if k in KEYS[:3] else int(v) if v else None) for k,v in r.items()} for r in reader]


def evaluate(records,out):
    if digest(BUNDLE/"plan.json")!=PLAN_SHA:
        raise ValueError("方案文件有变动")
    if out.exists():
        raise FileExistsError(out)
    tables=[];units=[];scans=[];primary={}
    with (d.PLAN.parent/"metrics.csv").open(encoding="utf8",newline="") as f:
        previous={(r["split"],r["model"]):r for r in csv.DictReader(f)
                  if r["outcome"]=="drop20" and r["penalty"]=="10.0"}
    for split in ("group","forward"):
        rows=[r for r in records if r["split"]==split]
        if len({(r["burst"],r["t"]) for r in rows})!=len(rows):
            raise ValueError("重复起点")
        if sorted(rows,key=lambda r:(r["burst"],r["t"]))!=rows:
            raise ValueError("起点顺序有误")
        policies=decisions(rows)
        data={k:np.array([bool(r[k]) for r in rows]) for k in OUTCOMES}
        full=np.ones(len(rows),bool)
        starts=~prior(rows)
        for flag in FLAGS:
            raw=np.array([r[flag] for r in rows],bool)
            tally=counts(data,raw,full)
            if flag in MODELS:
                earlier=previous[split,flag]
                if any(tally[k]!=int(earlier[v]) for k,v in
                       (("pairs","n"),("actions","alerts"),("drops","hits"))):
                    raise ValueError("与上一轮预警数量不符")
            scans.append(dict(split=split,flag=flag,**tally))
        for name,mask in (("all",full),("same_box",data["same_box"]),
                          ("first_prefix",starts),("later",~starts)):
            for policy,choice in {"population":full,**policies}.items():
                row=dict(split=split,scope=name,policy=policy,**counts(data,choice,mask))
                tables.append(row)
                primary[split,name,policy]=row
        for level in ("group","burst"):
            keys=np.array([r[level] for r in rows])
            for key in np.unique(keys):
                for policy,choice in {"population":full,**policies}.items():
                    units.append(dict(split=split,unit=level,name=str(key),policy=policy,
                                      **counts(data,choice,keys==key)))
        if split=="group":
            draws=placebo(rows,data)
    pick=primary["group","all","phase_onset"]
    groups=[r for r in units if r["split"]=="group" and r["unit"]=="group" and r["policy"]=="phase_onset"]
    if len(groups)!=12 or pick["origins"]!=1291 or pick["pairs"]!=1266 or pick["triples"]!=1241:
        raise ValueError("固定样本分母有变")
    null={}
    for key in ("U1_100","V_rate"):
        vals=np.array([r[key] for r in draws if r[key] is not None])
        null[key]={"n":len(vals),"median":float(np.median(vals)),"p95":float(np.quantile(vals,.95)),
                   "at_least_observed":int((vals>=pick[key]).sum())}
    wins=sum(g["U1"]>0 for g in groups)
    checks={"positive":pick["U1"]>0,"groups":2*wins>len(groups),
            "beat_both":all(pick["U1"]>primary["group","all",k]["U1"] for k in ("history_onset","late")),
            "same_box":primary["group","same_box","phase_onset"]["U1"]>0,
            "forward":primary["forward","all","phase_onset"]["U1"]>0,
            "above_placebo":pick["U1_100"]>null["U1_100"]["p95"]}
    remove=[ratio(pick["U1"]-g["U1"],pick["triples"]-g["triples"],100) for g in groups]
    summary=dict(commit=d.REV,source_sha256=d.PINS,plan_sha256=PLAN_SHA,previous_plan_sha256=d.PLAN_SHA,
                 groups=len(groups),positive_groups=wins,zero_groups=sum(g["U1"]==0 for g in groups),
                 equal_group_U1_100=sum(g["U1_100"] for g in groups)/len(groups),
                 without_group_U1_100=[min(remove),max(remove)],random_controls=null,
                 gates=checks,all_pass=all(checks.values()))
    out.mkdir(parents=True)
    for filename,rows in (("signals",records),("alerts",scans),("policy",tables),("units",units),("random",draws)):
        write(out/(filename+".csv"),rows,FIELDS if filename=="signals" else None)
    (out/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n","utf8",newline="\n")
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--data",type=Path,help="directory of the three original pinned tables")
    group.add_argument("--replay",action="store_true",help="use published de-identified flags and labels")
    p.add_argument("--out",type=Path,required=True,help="new result directory")
    args=p.parse_args()
    if args.out.exists():
        p.error("请选择尚不存在的输出目录")
    if args.replay:
        path=BUNDLE/"signals.csv"
        if digest(path)!=json.loads((BUNDLE/"frozen.json").read_text("utf8"))["signals_sha256"]:
            p.error("脱敏记录校验失败")
        records=signals(path)
    else:
        records=rebuild(args.data)
    print(json.dumps(evaluate(records,args.out)["gates"],ensure_ascii=False))


if __name__=="__main__":
    main()

