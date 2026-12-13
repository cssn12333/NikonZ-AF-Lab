"""Build the standalone results figure and a trace of a measured failure case."""

import argparse
import csv
import json
from pathlib import Path

from . import identity as study
from . import identity_model as model


def chart(data):
    def results(filename):
        with (data/filename).open(encoding="utf-8",newline="") as f:
            return {(r["policy"],float(r["p"]),int(r["lag_ms"])): r for r in csv.DictReader(f)
                    if r["split"]=="test"}

    vote,latch = results("scores.csv"),results("latch_scores.csv")
    ink,dim,teal,clay,grid = "#102d32","#496463","#087165","#a74824","#d2dbd5"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="900" viewBox="0 0 1180 900">',
           '<title>辅助观测在不同可靠度和延迟下的合成增益</title>',
           '<rect width="1180" height="900" fill="#f4f4ef"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def label(x,y,text,size=16,color=ink,align="start",weight=400):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{align}" '
                   f'font-weight="{weight}">{text}</text>')

    def line(x,y,u,v):
        svg.append(f'<path d="M{x} {y}L{u} {v}" stroke="{grid}"/>')

    label(46,52,"哪种线索值得保留？",30,weight=700)
    label(1134,49,"AF NIGHT   /   合成仿真   ·   非机身实测",17,teal,"end",600)
    label(46,92,"相对仅测距基准的前四张命中率变化，单位为百分点。青色表示改善，赭色表示损失。",17,dim)
    label(46,134,"参考条件    /    每项观测正确概率 90%    ·    附加通道延迟 40 ms",18,weight=600)
    fields = ["object_pp","return_pp","fast_pp","slow_pp","macro_pp"]
    titles = ["前景或背景","同一人回归","立即换人","延后换人","平均变化"]
    for j,t in enumerate(titles):
        label(430+j*167,176,t,17,dim,"end")
    line(46,189,1134,189)
    methods = [("box","只看框位"),("video","框位与画面"),("request","框位与选点记录"),
               ("fusion","全部线索"),("placebo","等成本无信息"),("fake_request","替换为无关选点")]
    for i,(mode,title) in enumerate(methods):
        y = 218+36*i
        label(46,y,title,18,ink,weight=600 if i==3 else 400)
        for j,field in enumerate(fields):
            value = float(vote[mode,.9,40][field])
            label(430+j*167,y,f"{value:+.2f}",18,teal if value>0 else clay,"end",600 if i==3 else 400)
    line(46,419,1134,419)
    label(46,460,"不同可靠度和延迟下的平均变化",22,weight=700)
    label(1134,458,"行    单项正确概率      /      列    延迟（ms）",15,dim,"end")
    panels = [(vote,"video","框位与画面"),(vote,"fusion","全部线索"),(latch,"fusion","独立诊断 · 只承诺一次")]
    for i,(table,mode,title) in enumerate(panels):
        xx = 46+i*367
        label(xx,509,title,18,weight=600)
        for j,lag in enumerate([0,40,100,180,300]):
            label(xx+74+60*j,544,lag,14,dim,"middle")
            for k,p in enumerate([.50,.65,.80,.90,.97]):
                value = float(table[mode,p,lag]["macro_pp"])
                x,y = xx+45+j*60,558+k*44
                if j==0:
                    label(xx+34,y+26,f"{100*p:.0f}%",14,dim,"end")
                color = teal if value>0 else clay if value<0 else dim
                alpha = min(.64,.04+abs(value)*.12)
                stroke = ink if p==.90 and lag==40 else "none"
                svg.append(f'<rect x="{x}" y="{y}" width="58" height="42" rx="3" '
                           f'fill="{color}" fill-opacity="{alpha:.2f}" stroke="{stroke}" stroke-width="1.5"/>')
                label(x+29,y+27,f"{value:+.2f}" if value else "0",14,ink,"middle",500)
    label(46,817,"前两图使用同一批留出种子，右图使用独立种子。边框为参考条件。零值可能表示证据太弱或到得太迟。",16,dim)
    label(46,853,"25 组条件中，两种融合规则均未同时通过全部 7 项门槛。平均命中率会掩盖换人时的损失。",17,ink,weight=600)
    (data/"results.svg").write_text("\n".join(svg+["</g></svg>"])+"\n",encoding="utf-8",newline="\n")


def failure(data):
    plan = study.load_protocol()
    gate = model.Gate(**json.loads((study.HERE/"frozen.json").read_text("utf-8"))["choice"])
    w = model.world(plan,"test","slow_far",26716)
    tape = model.packets(plan,w,.9,40)[0]
    decisions = list(model.decisions(model.experts(w.samples),tape,gate,"fusion"))
    primary,_ = study.windows(plan,w)
    baseline = model.trace({s.arrival_ms:s.choices[1] for s,i,d in decisions})
    fusion = model.trace({s.arrival_ms:s.choices[i] for s,i,d in decisions})
    cmds = {s.arrival_ms:(model.EXPERTS[i],round(s.choices[i],7)) for s,i,d in decisions}
    rows = []
    for t in sorted(set(primary)|set(cmds)):
        if t<w.event-20 or t>max(primary):
            continue
        expert,q = cmds.get(t,(None,None))
        rows.append(dict(t_ms=t,exposure=int(t in primary),command_arrived_q=q,expert_ms=expert,
                         truth_q=w.truth[t],baseline_q=baseline[t],fusion_q=fusion[t]))
    study.old.write_csv(data/"failure.csv",rows)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    out = p.parse_args().data
    if out.resolve()==study.HERE.resolve():
        p.error("使用独立输出目录")
    chart(out)
    failure(out)
