"""Make two local, no-overlay review pages. Compare only two completed independent returns."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import secrets

from .eye_review_data import DEMO_SEED, check, drawings, photos, token
from .forest import matches

PRIVATE = Path(__file__).resolve().parents[2]/"private"
DEFAULT = PRIVATE/"night"/"eye-review"
SOURCE = PRIVATE/"night"/"forest"
FILES = ("index.html", "second.html")
VERSION = "eye-review-1"
RADIUS = 4


def safe_folder(path):
    p = path.resolve()
    allowed = (DEFAULT, PRIVATE/"outputs")
    check(any(p!=a and p.is_relative_to(a) and a.resolve()==a for a in allowed), "仅限指定的私有目录下的新子目录")
    return p


def view(rows, seed, seat, practice):
    run = token(VERSION, "practice" if practice else "hard", seed)
    ident = token(run,"view",seat)
    order = sorted(rows,key=lambda r:token(seed,"shuffle",seat,r["key"]))
    cards = {token(ident,r["key"],seed):r for r in order}
    check(len(cards)==len(rows)==len({r["group"] for r in rows}), "图号或关联组重复")
    fingerprint = token([(key,hashlib.sha256(r["image"].encode()).hexdigest()) for key,r in cards.items()])
    meta = dict(schema=VERSION, session=run, view=ident, fingerprint=fingerprint, practice=practice)
    return meta,cards


def render(meta,cards):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    payload = dict(meta=meta,cards=[dict(token=k,image=r["image"]) for k,r in cards.items()])
    return template.replace("__DECK__",json.dumps(payload,separators=(",", ":")).replace("<","\\u003c"))


def pages(seed,practice):
    rows = drawings() if practice else photos(SOURCE,seed)
    sets = [view(rows,seed,i,practice) for i in range(2)]
    check([r["key"] for r in sets[0][1].values()] != [r["key"] for r in sets[1][1].values()],
          "两个盲序偶合，请另建批次")
    return sets


def prepare(path,practice):
    path = safe_folder(path)
    seed = DEMO_SEED if practice else secrets.token_hex(16)
    pairs = pages(seed,practice)
    path.mkdir(parents=True,exist_ok=False)
    control = dict(schema=VERSION,seed=seed,practice=practice,files=[])
    for name,(meta,cards) in zip(FILES,pairs):
        content = render(meta,cards).encode()
        (path/name).write_bytes(content)
        control["files"].append(hashlib.sha256(content).hexdigest())
    (path/"control.json").write_text(json.dumps(control,indent=2)+"\n",encoding="utf-8")
    print("已生成两份独立页面。",path, "每页",len(pairs[0][1]),"张，未填写任何答案。")


def validate_points(points):
    check(isinstance(points,list) and len(points)<=8,"点数不符")
    for p in points:
        check(type(p) is list and len(p)==2 and all(type(v) in (float,int) and
              0<=v<limit and math.isfinite(v) for v,limit in zip(p,(384,256))), "坐标越界")
    check(len({tuple(p) for p in points})==len(points), "坐标重复")


def validate(doc, meta, cards):
    check(type(doc) is dict and set(doc)=={"meta","reviewer","independent","answers"}, "答卷结构不符")
    check(doc["meta"]==meta and type(doc["meta"]["practice"]) is bool, "批次或视图不符")
    alias = doc["reviewer"]
    check(type(alias) is str and re.fullmatch("[a-zA-Z0-9_-]{2,20}",alias) and
          doc["independent"] is True, "缺少独立复核声明或复核代号")
    answers = doc["answers"]
    check(type(answers) is list and len(answers)==len(cards), "答卷不完整")
    indexed = {}
    for entry,(opaque,row) in zip(answers,cards.items()):
        check(type(entry) is dict and set(entry)=={"token","status","points"} and entry["token"]==opaque,
              "图号、顺序或视图不符")
        status,points = entry["status"],entry["points"]
        validate_points(points)
        check(status in ("marked","none","uncertain") and bool(points)==(status=="marked"), "状态与点数不符")
        indexed[row["key"]]=entry
    return indexed


def paired(docs,sets):
    check(len(docs)==len(sets)==2,"需两份答卷")
    mapped = []
    for doc,(meta,cards) in zip(docs,sets):
        mapped.append(validate(doc,meta,cards))
    check(sets[0][0]["session"]==sets[1][0]["session"] and sets[0][0]["view"]!=sets[1][0]["view"]
          and mapped[0].keys()==mapped[1].keys(), "需要同一批次的两个独立视图")
    check(docs[0]["reviewer"].lower()!=docs[1]["reviewer"].lower(), "两人代号重复")
    return mapped


def bucket(a):
    return a["status"] if not a["points"] else ("single" if len(a["points"])==1 else "multi")


def comparison(row,a,b):
    p,q = a["points"],b["points"]
    sa,sb = bucket(a),bucket(b)
    if "uncertain" in (sa,sb):
        status = "uncertain"
    elif "none" in (sa,sb):
        status = "both_none" if sa==sb else "visibility_split"
    elif len(p)!=1 or len(q)!=1:
        status = "multiple"
    else:
        status = "agree" if math.dist(p[0],q[0])<=RADIUS else "apart"
    line = dict(key=row["key"],group=row["group"],stratum=row["stratum"],A=sa,B=sb,status=status,
                n_A=len(p),n_B=len(q),matched_AB=matches(p,q,RADIUS) if p and q else None,
                distance_AB=math.dist(p[0],q[0]) if sa==sb=="single" else None)
    line["old_to_selected"] = (math.dist(row["original"][0],row["selected"][0])
                               if len(row["original"])==len(row["selected"])==1 else None)
    for field in ("original","selected"):
        target = row[field]
        line[field+"_available"] = bool(target)
        for who,pts in (("A",p),("B",q)):
            line[field+"_"+who] = math.dist(pts[0],target[0]) if status=="agree" and len(target)==1 else None
    return line


def summarize(lines):
    tally = Counter(r["status"] for r in lines)
    agreed = [r for r in lines if r["status"]=="agree"]
    data = dict(n=len(lines),groups=len(set(r["group"] for r in lines)),
                statuses={k:tally[k] for k in ("agree","apart","multiple","both_none","visibility_split","uncertain")},
                A_uncertain=sum(r["A"]=="uncertain" for r in lines),B_uncertain=sum(r["B"]=="uncertain" for r in lines),
                zero_AB=sum(r["distance_AB"]==0 for r in lines))
    for field in ("original","selected"):
        available = [r for r in agreed if r[field+"_A"] is not None]
        data[field] = dict(eligible=len(available), not_comparable=len(agreed)-len(available),
            both_hit=sum(max(r[field+"_A"],r[field+"_B"])<=RADIUS for r in available),
            zero_A=sum(r[field+"_A"]==0 for r in available),zero_B=sum(r[field+"_B"]==0 for r in available),
            zero_both=sum(max(r[field+"_A"],r[field+"_B"])==0 for r in available))
    paired_old = [r for r in lines if r["old_to_selected"] is not None]
    exact = [r for r in paired_old if r["old_to_selected"]==0]
    checkable = [r for r in exact if r["status"]=="agree"]
    data["old_vs_selected"] = dict(available=len(paired_old),zero=len(exact),
        agreed=len(checkable), both_hit=sum(max(r["selected_A"],r["selected_B"])<=RADIUS for r in checkable))
    return data


def report(lines,practice):
    groups = defaultdict(list)
    for line in lines:
        groups["all"].append(line)
        groups[line["stratum"]].append(line)
    title = "合成练习，不能作为实拍结果" if practice else "难例先导复核，非独立测试集"
    text = ["# "+title,"","两人各点一个且相距 ≤4 px 才进入单眼比较。任一不确定优先归类。其余依次分无点、多个点、单点。","",
            "| 分层 | 总图 | 单点一致 | 单点偏离 | 多点 | 均未见 | 可见性分歧 | 任一不确定 | 双人零距 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    summary = {k:summarize(v) for k,v in groups.items()}
    for k,d in summary.items():
        text.append("| "+" | ".join(map(str,[k,d["n"],*d["statuses"].values(),d["zero_AB"]]))+" |")
    text += ["","| 分层 | 比较对象 | 两人均 ≤4 px / 有可比坐标 | 一致单点中不可比 | A 零距 | B 零距 | 均零距 |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for k,d in summary.items():
        for field,title in (("original","旧标注"),("selected","选眼")):
            v = d[field]
            rate = f'{v["both_hit"]}/{v["eligible"]}' if v["eligible"] else "无分母"
            text.append(f'| {k} | {title} | {rate} | {v["not_comparable"]} | {v["zero_A"]} | {v["zero_B"]} | {v["zero_both"]} |')
    text.extend(["","上表仅比较双方一致的单点。旧标注缺失或多点、未选眼分别列为不可比。零距为坐标全同。多点匹配数仅供复查。各层抽样不等比例，不外推总体。"])
    old = summary["all"]["old_vs_selected"]
    text.extend(["", f'旧标注与选眼各有一个坐标的 {old["available"]} 张中，有 {old["zero"]} 张二者零距。'
                 f'仅在这批零距图中，双人单点一致 {old["agreed"]} 张，其中双方都在选眼 4 px 内的有 {old["both_hit"]} 张。'])
    return summary,"\n".join(text)+"\n"


def compare(path,inputs,out):
    path,out = safe_folder(path),safe_folder(out)
    control = json.loads((path/"control.json").read_text(encoding="utf-8"))
    seed,practice = control["seed"],control["practice"]
    check(control["schema"]==VERSION and type(practice) is bool and re.fullmatch("[0-9a-f]{32}",seed)
          and (seed==DEMO_SEED)==practice,"批次控制文件不符")
    sets = pages(seed,practice)
    for i,(meta,cards) in enumerate(sets):
        digest = hashlib.sha256(render(meta,cards).encode()).hexdigest()
        check(digest==control["files"][i]==hashlib.sha256((path/FILES[i]).read_bytes()).hexdigest(),"页面或数据版本已变化")
    docs = []
    for p in inputs:
        safe_folder(p)
        check(p.stat().st_size < 100000, "答卷过大")
        docs.append(json.loads(p.read_text(encoding="utf-8")))
    a,b = paired(docs,sets)
    lines = sorted([comparison(r,a[r["key"]],b[r["key"]]) for r in sets[0][1].values()],key=lambda r:r["key"])
    summary,text = report(lines,practice)
    out.mkdir(exist_ok=False,parents=True)
    with (out/"cases.csv").open("w",encoding="utf-8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(lines[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(lines)
    (out/"results.md").write_text(text,encoding="utf-8")
    result = dict(schema=VERSION,session=sets[0][0]["session"],practice=practice,
                  view_hashes=control["files"],counts=summary)
    (out/"counts.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(out/"results.md")


def main():
    cli = argparse.ArgumentParser(description="离线制作两份独立复标页，分别回收后再比对")
    commands = cli.add_subparsers(dest="cmd",required=True)
    for command in ("demo","prepare","compare"):
        sub = commands.add_parser(command)
        sub.add_argument("folder",type=Path)
        if command=="compare":
            sub.add_argument("returns",nargs=2,type=Path)
            sub.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    try:
        if args.cmd=="compare":
            compare(args.folder,args.returns,args.out)
        else:
            prepare(args.folder,args.cmd=="demo")
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
