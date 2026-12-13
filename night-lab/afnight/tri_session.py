"""Local direction evidence for calibrated, stationary three-card bursts."""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import argparse
import base64
import json
import hashlib
import re
import sys
import webbrowser
from datetime import datetime

import numpy as np
from PIL import Image, ImageOps
from .tri_read import measure,cv2
from .tri_vote import calibrate, classify, NAMES
from .tri_target import Setup

ROOT=Path(__file__).resolve().parents[2]
REF={"NEAR":"near","MF":"center","FAR":"far"}


def scan(path):
    """References and runs are always evaluated separately, JPEG takes precedence."""
    if not path.is_dir():
        raise ValueError("请选择实验总目录")
    def by_name(s):
        return tuple((1,int(v)) if v.isdigit() else (0,v.lower()) for v in re.split(r"(\d+)",s))
    groups={}
    for directory in path.iterdir():
        name=directory.name.upper()
        if not directory.is_dir() or not (name in REF or re.fullmatch("[AB][0-9]+",name)):
            continue
        if name not in REF:
            name=name[0]+f"{int(name[1:]):02d}"
        if name in groups:
            raise ValueError(f"重复目录 {name}")
        stems={}
        for f in directory.iterdir():
            if not f.is_file() or f.suffix.lower() not in (".nef",".png",".jpg",".jpeg"):
                continue
            ext="nef" if f.suffix.lower()==".nef" else "image"
            pair=stems.setdefault(f.stem.casefold(),{})
            if ext in pair:
                raise ValueError("同名文件 "+f.name)
            pair[ext]=f
        if not stems:
            raise ValueError("空目录 "+name)
        groups[name]=[stems[k].get("image") or stems[k]["nef"] for k in sorted(stems,key=by_name)]
    a,b=({n[1:] for n in groups if n.startswith(c) and n not in REF} for c in "AB")
    if not a or a!=b or not REF.keys()<=groups.keys():
        raise ValueError("需要 NEAR、MF、FAR 三组参考和成对的 A01、B01 等目录。")
    for n in REF:
        if len(groups[n])<3:
            raise ValueError(n+" 需要至少三张手动参考")
    return {k:groups[k] for k in [*REF,*sorted(set(groups)-REF.keys(),key=by_name)]}


def previews(gray,obs):
    chips=[]
    for c in obs:
        w=round(c["side"]*1.16)
        chip=cv2.getRectSubPix(gray,(w,w),(float(c["x"]),float(c["y"])))
        chip=cv2.resize(chip,(256,256),interpolation=cv2.INTER_AREA if w>256 else cv2.INTER_CUBIC)
        ok,img=cv2.imencode(".jpg",chip,[cv2.IMWRITE_JPEG_QUALITY,91])
        if not ok:
            raise ValueError("缩略图生成失败")
        chips.append(base64.b64encode(img).decode("ascii"))
    return chips


def record(group,filename,gray,show=False):
    row={"group":group,"file":filename,"cards":None,"flags":[]}
    try:
        cards=measure(gray)
    except ValueError as exc:
        row["error"]=str(exc)
        return row
    row["cards"]=cards
    row["flags"]=sorted({f for card in cards for f in card["flags"]})
    if show:
        row["chips"]=previews(gray,cards)
    return row


def classify_all(rows,synthetic=False):
    refs={k:[] for k in NAMES}
    warnings=[]
    for r in rows:
        if r["group"] not in REF:
            continue
        if r["cards"] is None:
            warnings.append(r["group"]+" 参考有定位失败，请复查。")
        else:
            refs[REF[r["group"]]].append(r["cards"])
            if r["flags"]:
                warnings.append(r["group"]+" 参考存在质量提示。")
    try:
        cal=calibrate(refs)
    except ValueError as exc:
        warnings.append("无法标定，所有方向留空。"+str(exc))
        cal=None
    # The registered classifier is kept intact. Explicitly suppress fragile readings in the field view.
    invalid_refs=any(r["group"] in REF and set(r["flags"]) & {"weak_frame","weak_match","weak_texture","undersampled"}
                     for r in rows)
    if invalid_refs:
        warnings.append("部分参考的外框、匹配或纹理不可靠。实用读数全部停用，请重拍。")
    for r in rows:
        if r["cards"] is None:
            r.update(reason="localization",guarded="unknown",index=None,ratios=None)
        else:
            r.update(classify(r["cards"],cal))
        r["display"]="unknown" if invalid_refs or r["flags"] else r["guarded"]
    return {"schema":1,"synthetic":synthetic,"warnings":list(dict.fromkeys(warnings)),
            "calibration":asdict(cal) if cal else None,"rows":rows}


def session(path,show=False,et_path=None):
    groups=scan(path)
    if any(p.suffix.lower()==".nef" for files in groups.values() for p in files):
        sys.path.insert(0,str(ROOT/"af-lab"))
        from aflab.burst import find_et,read_image,get_metadata
        et=find_et(et_path)
        if not et:
            raise ValueError("仅 NEF 需要 ExifTool，也可使用统一的 JPEG。")
    rows=[]
    spec=None
    seen={}
    for name,paths in groups.items():
        print("读取",name,len(paths),flush=True)
        raws=[p for p in paths if p.suffix.lower()==".nef"]
        metadata=dict(zip(raws,get_metadata(et,raws))) if raws else {}
        for f in paths:
            if f in metadata:
                im,origin=read_image(f,et,metadata[f])
                gray=np.asarray(im.convert("L"))
            else:
                with Image.open(f) as im:
                    origin=im.format
                    gray=np.asarray(ImageOps.exif_transpose(im).convert("L"))
            if spec is None: spec=(origin,gray.shape)
            if spec!=(origin,gray.shape):
                raise ValueError(f"{name}/{f.name} 图像类型、方向或尺寸不同。")
            key=hashlib.blake2b(np.ascontiguousarray(gray),digest_size=24).digest()
            if key in seen:
                raise ValueError(f"照片亮度完全重复 {name}/{f.name} 与 {seen[key]}，请核对输入。")
            seen[key]=f"{name}/{f.name}"
            rows.append(record(name,f.name,gray,show))
    return classify_all(rows,(path/".aflab-synthetic").exists())


def demo():
    from .tri_optics import generate
    s=Setup(85,4,3)
    rows=[]
    k=0
    for g,steps in {"NEAR":[1]*3,"MF":[0]*3,"FAR":[-1]*3,
                    "A01":[-1,-.5,0,.5,1,.25,-.25,-.75,0],"B01":[0]*9}.items():
        for i,step in enumerate(steps,1):
            k+=1
            profile="base" if g!="B01" else ("base","shake","dim","processing","tilt","side_glare",
                                              "wrong_reference","base","base")[i-1]
            gray,env=generate(s,step,seed=500+k,profile=profile,ss=2,rig=22)
            row=record(g,f"SYN_{k:02d}.png",gray,True)
            row.update(truth=step,condition=profile)
            rows.append(row)
    return classify_all(rows,True)


def write(result,dest):
    if dest.exists():
        raise FileExistsError("输出目录已存在 "+str(dest))
    dest.mkdir(parents=True)
    compact={**result,"rows":[{k:v for k,v in r.items() if k!="chips"} for r in result["rows"]]}
    raw=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    page=Path(__file__).with_name("tri_session.html").read_text("utf-8")
    (dest/"index.html").write_text(page.replace("@@DATA@@",raw.replace("<",r"\u003c")),"utf-8",newline="\n")
    (dest/"readings.json").write_text(json.dumps(compact,ensure_ascii=False,allow_nan=False,
                                                  separators=(",",":"))+"\n","utf-8",newline="\n")
    return (dest/"index.html").resolve()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument("--input",type=Path)
    choice.add_argument("--demo",action="store_true")
    parser.add_argument("--show-charts",action="store_true",help="本机网页内嵌三张卡片的裁片")
    parser.add_argument("--out",type=Path)
    parser.add_argument("--exiftool")
    args=parser.parse_args()
    cv2.setNumThreads(1)
    gui=not args.demo and args.input is None
    if gui:
        import tkinter as tk
        from tkinter import filedialog,messagebox
        ui=tk.Tk()
        ui.withdraw()
        folder=filedialog.askdirectory(title="选择含 NEAR、MF、FAR 和 A01、B01 的实验目录")
        if not folder:
            ui.destroy()
            return
        args.input=Path(folder)
    path=args.out or ROOT/"private/outputs/three"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    try:
        if path.exists():
            raise FileExistsError(path)
        if not args.demo and path.resolve().is_relative_to((ROOT/"night-lab").resolve()):
            raise ValueError("实拍结果请写到项目外。")
        report=demo() if args.demo else session(args.input,args.show_charts,args.exiftool)
        target=write(report,path)
        print(target)
        if gui: webbrowser.open(target.as_uri())
    except Exception as e:
        if not gui: raise
        messagebox.showerror("未生成报告",str(e))
    finally:
        if gui: ui.destroy()


if __name__=="__main__":
    main()
