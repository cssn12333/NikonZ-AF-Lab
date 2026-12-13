"""Replay timestamped, label-free side observations. No scoring or camera access."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import json
from math import isfinite
from pathlib import Path

from . import identity as study
from . import identity_model as model
from .identity_latch import latched

RANGE = ("sample_ms","q")
CUE = tuple(model.Cue.__dataclass_fields__)


def rows(path, fields):
    with path.open(encoding="utf-8-sig",newline="") as f:
        data = csv.DictReader(f)
        if tuple(data.fieldnames or [])!=fields:
            raise ValueError("列必须严格匹配且不含标签 "+",".join(fields))
        for row in data:
            if None in row or None in row.values():
                raise ValueError("CSV 列数不一致")
            yield row


def load_range(path):
    tape = []
    for row in rows(path,RANGE):
        t = int(row["sample_ms"])
        if t<0 or tape and t!=tape[-1][0]+model.CFG.sample_ms:
            raise ValueError("测距时间必须位于等间隔 20 ms 网格，缺测保留空行")
        q = float(row["q"]) if row["q"] else None
        if q is not None and (not isfinite(q) or q<=0):
            raise ValueError("无效位置读数")
        tape.append((t,q))
    if not any(x is not None for _,x in tape):
        raise ValueError("至少需要一次有效测距")
    return tape


def load_cues(path):
    tape = []
    for row in rows(path,CUE):
        t,ready = int(row["captured_ms"]),int(row["ready_ms"])
        if t<0 or t>ready or tape and ready<tape[-1].ready_ms:
            raise ValueError("请按送达时间排序并核对非负延迟")
        values = []
        for key in CUE[2:]:
            if not row[key] and key in ("same","human","request_x"):
                values.append(None)
            else:
                v = float(row[key])
                if not 0<=v<=1:
                    raise ValueError("位置、概率及置信度应在 0 到 1 之间")
                values.append(v)
        tape.append(model.Cue(t,ready,*values))
    return tape


def replay(samples,cues,mode,latch=False):
    frozen = json.loads((study.HERE/"frozen.json").read_text(encoding="utf-8"))
    gate = model.Gate(**frozen["choice"])
    steps = model.experts(samples)
    if latch and mode!="baseline":
        plan = latched(samples,steps,cues,gate,mode)
    else:
        plan = model.decisions(steps,cues,gate,mode)
    rows = []
    for step,index,weight in plan:
        rows.append(dict(sample_ms=step.sample_ms,ready_ms=step.ready_ms,arrival_ms=step.arrival_ms,
                         jump_ms=step.jump_ms,weights=round(weight,8),expert_ms=model.EXPERTS[index],
                         command_q=round(step.choices[index],10)))
    return rows


def example(out):
    plan = study.load_protocol()
    w = model.world(plan,"test","return_far",26712)
    cues = model.packets(plan,w,.9,40)[0]
    study.old.write_csv(out/"range.csv",[dict(sample_ms=t,q=q) for t,q in w.samples])
    study.old.write_csv(out/"cues.csv",[asdict(c) for c in cues])


def main(argv=None):
    cli = argparse.ArgumentParser(description="时间对齐的测距与外部观测回放。只输出合成指令。")
    cli.add_argument("--range",type=Path,dest="range_csv",help="每 20 ms 一行测距，q 单位 m⁻¹")
    cli.add_argument("--cues",type=Path,help="附加观测，按可用时间排序")
    cli.add_argument("--example",action="store_true",help="在空白输出目录创建并回放合成样例")
    cli.add_argument("--mode",choices=("baseline","box","video","request","fusion"),default="video")
    cli.add_argument("--latch",action="store_true",help="采用单向承诺诊断规则")
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args(argv)
    if args.out.resolve()==study.HERE.resolve():
        cli.error("使用独立输出目录")
    if args.example:
        if args.range_csv or args.cues or (args.out.exists() and any(args.out.iterdir())):
            cli.error("示例需使用独立空目录，不同时提供其他数据")
        args.out.mkdir(parents=True,exist_ok=True)
        example(args.out)
        args.range_csv,args.cues = args.out/"range.csv",args.out/"cues.csv"
    if not (args.range_csv and args.cues):
        cli.error("请同时提供 --range 与 --cues，或指定 --example")
    target = args.out/"commands.csv"
    if target.resolve() in (args.range_csv.resolve(),args.cues.resolve()):
        cli.error("输出不能覆盖测距或辅助输入")
    result = replay(load_range(args.range_csv),load_cues(args.cues),args.mode,args.latch)
    args.out.mkdir(parents=True,exist_ok=True)
    study.old.write_csv(target,result)
    print(f"{len(result)} simulated commands")


if __name__=="__main__":
    main()
