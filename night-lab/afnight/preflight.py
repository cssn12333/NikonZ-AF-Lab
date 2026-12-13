"""Read-only preflight for the MF/A01/B01 still-AF protocol.

The tool never changes a picture or selects a new keeper. It reports observed
gaps, mixed groups, inconsistent JPEG/NEF pairs and metadata limitations only.
"""
from __future__ import annotations
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime
from html import escape
import json
from pathlib import Path
import re
from statistics import median
import sys
import webbrowser

from .burst56 import decode, FIELDS

ROOT=Path(__file__).resolve().parents[2]
SUPPORTED={"NIKON Z5_2", "NIKON Z 9", "NIKON Z f"}
LOCKED=("Model","FirmwareVersion","LensModel","LensFirmwareVersion","FocalLength",
        "FNumber","ExposureTime","ISO","Orientation","CropHiSpeed")
AF=("FocusMode","AFAreaMode")
SAME=LOCKED+AF+("ShutterCount","FocusResult","AFCoordinatesAvailable",
                "AFImageWidth","AFImageHeight","AFAreaXPosition","AFAreaYPosition",
                "AFAreaWidth","AFAreaHeight","LensPositionAbsolute","MakerNotes0x56")
TAGS=SAME+("SubSecDateTimeOriginal","DateTimeOriginal","ShootingMode","ExifToolVersion")+FIELDS
TIME=re.compile(r"^(\d{4}:\d\d:\d\d \d\d:\d\d:\d\d)\.(\d{1,9})(Z|[+-]\d\d:\d\d)?$")


def clock(meta):
    """Nominal integer nanoseconds since a common origin, resolution and zone flag."""
    m=TIME.fullmatch(str(meta.get("SubSecDateTimeOriginal","")))
    if not m:
        return None
    try:
        delta=datetime.strptime(m[1],"%Y:%m:%d %H:%M:%S")-datetime(2000,1,1)
    except ValueError:
        return None
    z=(m[3] or "").replace("Z","+00:00")
    ticks=(delta.days*86400+delta.seconds)*10**9+int(m[2].ljust(9,"0"))
    return ticks,10**(9-len(m[2])),z


def pair(raw,jpg):
    """Returns (usable, reasons). Basenames alone cannot authenticate a pair."""
    conflicts=[key for key in SAME+("DateTimeOriginal",) if key in raw and key in jpg and raw[key]!=jpg[key]]
    a,b=clock(raw),clock(jpg)
    if a and b:
        res=max(a[1],b[1])
        if a[0]//res!=b[0]//res or (a[2] and b[2] and a[2]!=b[2]):
            conflicts.append("SubSecDateTimeOriginal")
    if conflicts:
        return False,"同名文件冲突 "+" / ".join(conflicts)
    count=raw.get("ShutterCount")
    if (raw.get("Model") and raw["Model"]==jpg.get("Model") and
            ((type(count) is int and count==jpg.get("ShutterCount")) or (a and b and a[:2]==b[:2]))):
        return True,None
    return False,"同名文件缺少核对证据"


def descriptor(meta):
    """A missing/unsupported byte layout cannot be asserted to mean single shot."""
    named=tuple(meta.get(k) for k in FIELDS)
    if meta.get("Model") not in SUPPORTED:
        return None,"unknown","未验证的机型，未解析原始连拍块"
    blob=meta.get("MakerNotes0x56","")
    if not isinstance(blob,str) or not blob.startswith("base64:"):
        return None,"unknown","无可读 0x0056"
    try:
        block=base64.b64decode(blob[7:],validate=True)
        d=decode(block)
    except ValueError:
        return None,"unknown","连拍块布局未知或内容异常"
    expected=d.values() if d else (None,)*len(FIELDS)
    if named==expected:
        if d:
            return d,"match",None
        return None,"empty",None
    if all(a is None for a in named) and d and block[4]==0 and d.kind==0:
        return d,"low_byte","起始字段低字节为零，使用独立拆解值"
    return None,"conflict","工具字段与原始块不一致"


def _natural(row):
    """aflab.burst.runs sorts the casefolded stem, not the extension."""
    stem=Path(row["file"]).stem.casefold()
    return tuple((0,int(k)) if k.isdigit() else (1,k.lower()) for k in re.split(r"(\d+)",stem))


def _check_ordinals(rows,note):
    """Compare all available evidence per burst, even across missing fields."""
    seen={}
    offsets={}
    for row in rows:
        key,number=row["key"],row["number"]
        if key is None:
            continue
        first=seen.setdefault((key,number),row)
        if first is not row:
            note("error",f"{first['file']} 与 {row['file']} 同一起始标识下帧号重复（{number}）")
        if row["_shutter"] is not None:
            offset=row["_shutter"]-number
            expected,other=offsets.get(key,(offset,row["file"]))
            if offset!=expected:
                note("error",f"{other} 至 {row['file']} 快门编号与帧号增量不符，核对原件，暂停估计帧率")
            offsets[key]=offset,row["file"]


def _blind_preview(rows,order,natural,note):
    """Predict v0.1 manifest frame and breakBefore when metadata agree."""
    if any(r["pair"]=="conflict" for r in rows):
        for row in rows:
            row["blind_frame"]=row["blind_break"]=None
        note("warn","同名配对待核对，无法预计盲评统计顺序和断点")
        return None
    counted=order=="快门编号"
    sequence=rows if counted else natural
    previous=None
    for index,row in enumerate(sequence,1):
        current=row["_shutter"]
        row["blind_frame"]=index
        row["blind_break"]=previous is not None and current is not None and current!=previous+1
        previous=current
    if not counted:
        note("warn","缺少唯一快门计数，盲评统计预计按自然文件名排序，不继承连拍帧号")
        if len({_natural(r) for r in natural})!=len(natural):
            note("warn","有文件名自然排序同位，盲评统计顺序须核对")
    if any(r["blind_frame"]!=i for i,r in enumerate(rows,1)):
        note("warn","盲评统计预计顺序与预检不同，核查文件名回卷，暂不引用最长连续未清晰张数")
    if any(r["gap"] and not r["blind_break"] for r in rows):
        note("warn","预检发现的断点可能被盲评跨过，暂不引用最长连续未清晰张数")
    return "快门编号" if counted else "自然文件名"


def parse_run(name, items):
    """Each item is (display basename, primary tags, optional paired JPEG tags)."""
    normal=name!="MF"
    issues=defaultdict(list)
    def note(level,message):
        if message not in issues[level]:
            issues[level].append(message)
    rows=[]
    for label,first,jpg in items:
        valid=True
        if jpg is not None:
            valid,error=pair(first,jpg)
            if not valid:
                note("error",label+" "+error)
        meta=first if valid else {}
        d,state,reason=descriptor(meta)
        if normal and reason:
            note({"conflict":"error","unknown":"warn","low_byte":"info"}[state],reason)
        if normal and state=="empty":
            note("warn","起始块空，无法核对是否单趟")
        if normal and meta.get("FocusMode")!="AF-C":
            note("warn","模式并非明确的 AF-C")
        if not normal and meta.get("FocusMode") not in ("MANUAL","Manual","MF"):
            note("warn","MF 参考无明确手动记录")
        count=meta.get("ShutterCount")
        if type(count) is not int:
            count=None
        rows.append({"file":label,"decoded":state,"key":d.values()[:4] if d else None,
                     "number":d.shot if d else None,"_shutter":count,"_clock":clock(meta),
                     "_meta":meta,"pair":"single" if jpg is None else ("checked" if valid else "conflict")})
    if not rows:
        raise ValueError("输入为空 "+name)
    stamp={r["key"] for r in rows if r["key"] is not None}
    known=all(r["key"] for r in rows)
    consistent=known and len(stamp)==1
    if normal and len(stamp)>1:
        note("error","出现多个连拍起始标识，疑似混入多趟")
    if normal:
        _check_ordinals(rows,note)
    serial=[r["_shutter"] for r in rows if r["_shutter"] is not None]
    if len(set(serial))!=len(serial):
        note("error","快门编号重复")
    # Preserve the original enumeration for ties, e.g. DSC_1 and DSC_01.
    natural=sorted(rows,key=_natural)
    order="自然文件名"
    if len(serial)==len(rows) and len(set(serial))==len(rows):
        rows.sort(key=lambda r:r["_shutter"])
        order="快门编号"
    elif consistent and len({r["number"] for r in rows})==len(rows):
        rows.sort(key=lambda r:r["number"])
        order="连拍帧号"
    else:
        rows=natural
    if normal and consistent and rows[0]["number"]!=1:
        note("warn","首个记录的帧号不是 1，开头可能不全")
    previous=None
    for row in rows:
        row["gap"]=False
        if previous is not None and normal:
            for field,key in [("number","帧号"),("_shutter","快门编号")]:
                if field=="number" and (not row["key"] or row["key"]!=previous["key"]):
                    continue
                left,right=previous[field],row[field]
                if left is not None and right is not None and right-left!=1:
                    row["gap"]=True
                    note("error",f"{row['file']} 前后{key}不连续（差 {right-left}）")
        previous=row
    blind_order=_blind_preview(rows,order,natural,note) if normal else None
    duration=rate=interval=largest=None
    t=[r["_clock"] for r in rows]
    timing=all(t) and len({x[2] for x in t})==1
    if normal and not timing:
        note("warn","无可统一的亚秒时钟，跳过帧率")
    if normal and timing and len(t)>1:
        dt=[(b[0]-a[0])/1e9 for a,b in zip(t,t[1:])]
        if min(dt)<=0:
            note("warn","拍摄时刻重复或逆序，跳过帧率")
        else:
            duration=(t[-1][0]-t[0][0])/1e9
            interval=round(median(dt)*1000,3)
            largest=round(max(dt)*1000,3)
            if max(dt)>2*median(dt):
                note("warn","最大间隔超过中位数的两倍，核对中途停顿")
            if consistent and not issues.get("error"):
                rate=round((len(rows)-1)/duration,3)
    for row in rows:
        row["t_ms"]=round((row["_clock"][0]-t[0][0])/1e6,3) if timing else None
    return {"name":name,"count":len(rows),"order":order,"blind_order":blind_order,"keys":len(stamp),
            "source":dict(Counter(r["decoded"] for r in rows)),
            "complete_start_ids":consistent,"span_s":duration,"nominal_fps":rate,
            "median_ms":interval,"max_ms":largest,"notes":dict(issues),"rows":rows}


def evaluate(groups, demo=False):
    if "MF" not in groups or not any(k.startswith("A") for k in groups) or (
       {k[1:] for k in groups if k.startswith("A")}!={k[1:] for k in groups if k.startswith("B")}):
        raise ValueError("需要 MF 和成对的 A、B 文件夹")
    results=[parse_run(name,items) for name,items in groups.items()]
    shared=defaultdict(set)
    stamps=defaultdict(set)
    settings=defaultdict(set)
    warnings=[]
    for g in results:
        for row in g["rows"]:
            model=row["_meta"].get("Model")
            if row["_shutter"] is not None and model:
                shared[model,row["_shutter"]].add(g["name"])
            if row["key"] is not None:
                stamps[model,row["key"]].add(g["name"])
            for k in LOCKED+AF+("ExifToolVersion",):
                if g["name"]=="MF" and k in AF:
                    continue
                settings[k].add(str(row["_meta"].get(k,"未记录")))
            for key in ("_meta","_clock","_shutter"):
                del row[key]
    for kind,index in (("快门编号",shared),("连拍标识",stamps)):
        for names in index.values():
            if len(names)>1:
                msg="、".join(sorted(names))+" 共享"+kind+"，核对跨组重复或编号回卷"
                if msg not in warnings:
                    warnings.append(msg)
    for key,vals in settings.items():
        if len(vals)>1 or "未记录" in vals:
            warnings.append(key+" 变化或缺失")
    return {"schema":1,"demo":demo,"groups":results,"warnings":warnings,
            "settings":{k:sorted(v) for k,v in settings.items()}}


def from_photos(folder, executable=None):
    sys.path.insert(0,str(ROOT/"af-lab"))
    from aflab.burst import find_et,runs,exif_call
    et=find_et(executable)
    if not et:
        raise ValueError("请提供 ExifTool。")
    groups={}
    for run, pairs in runs(Path(folder)).items():
        files=list(dict.fromkeys(f for pair0 in pairs for f in pair0))
        data=json.loads(exif_call(et,["-j","-n","-b","-Error","-Warning",*("-"+k for k in TAGS)],files))
        by_path={}
        for entry in data:
            key=Path(entry.pop("SourceFile")).resolve()
            if entry.get("Error") or (entry.get("Warning") and not entry["Warning"].startswith("[minor]")):
                raise ValueError("读取警告，请先核查完整文件 "+key.name)
            by_path[key]={k:v.strip() if isinstance(v,str) else v for k,v in entry.items() if k in TAGS}
        groups[run]=[(pic.name,by_path[info.resolve()],by_path[pic.resolve()] if info!=pic else None)
                     for pic,info in pairs]
    return evaluate(groups,(Path(folder)/".aflab-synthetic").exists())


def demo_groups():
    from .burst56 import Descriptor
    demo={}
    for group,start,seq in [("MF",0,[1]),("A01",112,[1,2,3,4]),("B01",121,[1,2,4]),
                            ("A02",136,[2,3,4]),("B02",145,[1,2,3,4]),
                            ("A03",9999,[1,2,3,4]),("B03",201,[1,2,4]),
                            ("A04",232,[1,2,3]),("B04",240,[1,2,3])]:
        rows=[]
        for i in seq:
            d=Descriptor(1,100,start,0,i) if start else None
            block=d.block(1) if d else b"0100"+bytes(12)
            m={"Model":"NIKON Z5_2","FirmwareVersion":"DEMO","LensModel":"DEMO",
               "FocalLength":85,"FNumber":4,"ISO":400,"ExposureTime":.000625,
               "LensFirmwareVersion":"demo","Orientation":1,"CropHiSpeed":"demo",
               "FocusMode":"AF-C" if start else "MANUAL","AFAreaMode":193,
               "ExifToolVersion":"demo","ShutterCount":start+i-1,
               "MakerNotes0x56":"base64:"+base64.b64encode(block).decode("ascii"),
               "SubSecDateTimeOriginal":f"2000:01:01 00:00:00.{(i-1)*14:02d}"}
            if d and block[4]:
                m.update(zip(FIELDS,d.values()))
            number=start+i-1
            if group in ("A03","B03","B04") or (group=="A04" and i==2):
                del m["ShutterCount"]
            if group=="A03":
                number=(number-1)%9999+1
            if group=="A04" and i==3:
                m["ShutterCount"]+=1
            if group=="B04":
                if i==2:
                    del m["MakerNotes0x56"]
                if i==3:
                    m["MakerNotes0x56"]=rows[0][1]["MakerNotes0x56"]
            rows.append((f"SAMPLE_{number:04d}.JPG",m,None))
        demo[group]=rows
    return demo


def render(rep):
    def e(value):
        return escape("—" if value is None else str(value))
    def table(headers,rows):
        h="".join("<th>"+e(k)+"</th>" for k in headers)
        b="".join("<tr>"+"".join("<td>"+e(x)+"</td>" for x in r)+"</tr>" for r in rows)
        return '<div class="table"><table><thead><tr>'+h+"</tr></thead><tbody>"+b+"</tbody></table></div>"
    groups=rep["groups"]
    banner="合成演示 · 非实拍" if rep["demo"] else "本机文件 · 含文件名"
    labels={"error":"核对","warn":"注意","info":"记录"}
    stats=[]
    detail=[]
    for g in groups:
        notes=g["notes"]
        stats.append([g["name"],g["count"],g["keys"],g["nominal_fps"],g["median_ms"],g["max_ms"],
                      "核对" if notes.get("error") else "注意" if notes.get("warn") else "已读取"])
        text="".join(f'<p class="{k}">{labels[k]}　{e(m)}</p>' for k,v in notes.items() for m in v)
        rows=table(["文件","预检序","预计盲评序","趟内帧号","预检断点","预计盲评断点","相对 ms","配对","0x56"],
                   [(r["file"],i,r.get("blind_frame"),r["number"],"有" if r["gap"] else "—",
                     {True:"有",False:"无"}.get(r.get("blind_break")),r["t_ms"],r["pair"],r["decoded"])
                    for i,r in enumerate(g["rows"],1)])
        order="预检按"+e(g["order"])
        if g["name"]!="MF":
            order+=" · 盲评统计预计按"+e(g["blind_order"]) if g.get("blind_order") else " · 盲评统计顺序待核对"
        detail.append(f'<section><h2>{e(g["name"])}　<small>{order}</small></h2>{text}'
                      f'<details><summary>展开 {g["count"]} 条记录</summary>{rows}</details></section>')
    flags="。".join(e(m) for m in rep["warnings"]) or "未发现跨组编号冲突或所查设置变化。"
    view=table(["组","张","起始标识数","估计 fps","中位间隔 ms","最大间隔 ms","组内情况"],stats)
    settings=table(["所查字段","出现的值"],[(k," / ".join(v)) for k,v in rep["settings"].items()])
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>AF LAB · 连拍检查</title><style>
body{background:#f3f5f0;color:#143333;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;margin:0 auto 60px;width:min(980px,92%)}
header,section{margin:16px auto;background:white;border:1px solid #d1dbd3;border-radius:10px;padding:20px 24px;overflow-wrap:anywhere}
header{background:#15383a;color:white;padding:22px 24px}header b{color:#f5d18a}h1,h2,p{margin:6px 0}h2{font-size:20px}
small,summary{color:#38645c;font-weight:400}.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}
td,th{padding:8px;border-bottom:1px solid #dce5e0;text-align:left;white-space:nowrap}th{background:#eaf2ed}
summary{cursor:pointer;margin-top:12px}.error{color:#a32520}.warn{color:#915409}.info{color:#0a6555}
</style><header><b>AF LAB　/　"""+banner+"""</b><h1>这些照片能算作同一趟吗？</h1>
<p>一趟一个起始标识。先核对混组、断点和意外变化，再看清晰度。仅检查文件记录，不根据照片内容删选。</p></header>
<section><h2>各趟连续性</h2>"""+view+"""<p>帧率按预检顺序计算，用相邻间隔数除以首末时间差。时钟不足、混组、编号冲突、内部断档或标识不全时留空。开头缺帧时仅估计现有片段，末尾是否少拷贝无法确认。</p>
</section><section><h2>盲评统计会重新排序</h2>
<p>盲评 v0.1 不读取本报告。快门编号齐全且唯一时按编号排序，否则按自然文件名排序。仅当相邻两张都有快门编号且后者不等于前者加一时才断开连续计数。连拍帧号和本页断点不会传入盲评。</p>
<p>展开各趟核对。预计盲评序指统计顺序，与随机看图顺序无关。断点标在后一张，空栏不证明连续。预计结果假设两边读取同一批文件和元数据。揭盲后按组名和文件名核对 manifest.json 中的 frame 与 breakBefore。</p>
<p class="warn">保留原件。混趟先按实际趟次整理副本，缺图先回卡补拷。文件名回卷时，只给副本按确认的时序加等宽序号，同拍 JPEG 和 NEF 保持同名。改名不能补断点。顺序或断点未核清时，不引用“最长连续未清晰”。</p>
</section><section><h2>跨组核对</h2><p>"""+flags+"""</p><details><summary>查看设置</summary>"""+settings+"""</details></section>"""+"".join(detail)+"""
<p>low_byte 表示起始信息低字节为零，独立拆解恢复。match 为两路一致，empty 为空块，unknown 未核实，conflict 有矛盾。single 为单个文件，checked 已核对双文件。标识缺失不能证明单拍。</p>
<p>本页不证明是否按住 AF-ON、画面真实清晰或主体识别正确。用于核查的本地文件含文件名，请勿直接上传。</p></html>"""


def write(report,out):
    out.mkdir(exist_ok=False,parents=True)
    (out/"preflight.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                      "utf-8",newline="\n")
    (out/"index.html").write_text(render(report),"utf-8",newline="\n")
    return out/"index.html"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group()
    g.add_argument("--demo",action="store_true")
    g.add_argument("--input",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--exiftool")
    a=p.parse_args()
    out=a.out or ROOT/"private/outputs/preflight"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    gui=not a.demo and a.input is None
    if gui:
        import tkinter as tk
        from tkinter import filedialog,messagebox
        root=tk.Tk()
        root.withdraw()
        folder=filedialog.askdirectory(title="选择含 MF、A01、B01 等子目录的总目录")
        if not folder:
            root.destroy()
            return
        a.input=Path(folder)
    try:
        if out.exists():
            raise FileExistsError(out)
        report=evaluate(demo_groups(),True) if a.demo else from_photos(a.input,a.exiftool)
        target=write(report,out).resolve()
        print(target)
        if gui:
            webbrowser.open(target.as_uri())
    except Exception as exc:
        if not gui:
            raise
        messagebox.showerror("检查失败",str(exc))
    finally:
        if gui:
            root.destroy()


if __name__=="__main__":
    main()
