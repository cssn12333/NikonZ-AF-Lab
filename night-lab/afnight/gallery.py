"""Local-only comparison of Nikon Z5II camera JPEG and NEF metadata.
Only the fixed headers indexed by examples/gallery/headers.csv are accepted.
"""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import argparse, csv, json
from struct import unpack_from

from .burst56 import FIELDS, decode, read_tags
INDEX = Path(__file__).resolve().parents[1]/"examples/gallery/headers.csv"
RECT = "AFImageWidth AFImageHeight AFAreaXPosition AFAreaYPosition AFAreaWidth AFAreaHeight".split()
TAGS = ("Model FirmwareVersion FocusMode AFAreaMode AFInfo2Version AFDetectionMethod AFCoordinatesAvailable "
        "AFPointsUsed FocusResult Orientation LensModel LensPositionAbsolute FocusDistance FocalLength "
        "ShutterCount SubSecDateTimeOriginal PixelShiftActive ShootingMode").split()+RECT+list(FIELDS)
FILE_COUNTS = {"PB": 58, "DK":24, "DKP":6, "OP":66}
EMPTY=(None,)*len(FIELDS)


def read_ifd(data, pos, key, kind, n=None):
    """Read one bounded little-endian value. Only the declared types are accepted."""
    if pos<8 or pos+2>len(data):
        raise ValueError("IFD offset")
    length=unpack_from("<H",data,pos)[0]
    if pos+6+length*12>len(data):
        raise ValueError("IFD incomplete")
    found=[]
    for i in range(length):
        p=pos+2+12*i
        code,t,count,start=unpack_from("<HHII", data, p)
        if code!=key:
            continue
        if t!=kind or not count or (n is not None and count!=n):
            raise ValueError(f"Unexpected field layout {code:#x}")
        size=count*{2:1,3:2,4:4,7:1}[t]
        if size<=4:
            start=p+8
        if start+size>len(data):
            raise ValueError(f"Incomplete field {code:#x}")
        found.append(data[start:start+size])
    if len(found)!=1:
        raise ValueError(f"Expected one field {key:#x}")
    return found[0]


def ifd0(data):
    if len(data)<8 or data[:4]!=b"II*\0":
        raise ValueError("Not a little endian TIFF")
    return unpack_from("<I",data,4)[0]


def parse(data):
    """Only supports the first APP1 layout in this corpus, and little-endian NEFs."""
    if data[:2]==b"\xff\xd8":
        if data[2:4]!=b"\xff\xe1" or data[6:12]!=b"Exif\0\0":
            raise ValueError("Unexpected JPEG")
        end=4+int.from_bytes(data[4:6],"big")
        if end>len(data):
            raise ValueError("Incomplete APP1")
        data=data[12:end]
    first=ifd0(data)
    if read_ifd(data, first, 0x110, 2).rstrip(b" \0")!=b"NIKON Z5_2":
        raise ValueError("Wrong model")
    pos=int.from_bytes(read_ifd(data, first, 0x8769, 4, 1),"little")
    maker=read_ifd(data, pos, 0x927C,7)
    if not maker.startswith(b"Nikon\0\x02"):
        raise ValueError("MakerNote")
    nikon=maker[10:]
    offset=ifd0(nikon)
    block=read_ifd(nikon,offset,0x56,7,16)
    af=read_ifd(nikon,offset,0xb7,7,80)
    if af[:4]!=b"0402" or af[7] not in (0,1):
        raise ValueError("AF layout")
    mode=read_ifd(nikon,offset,7,2).rstrip(b" \0").decode("ascii")
    shooting=int.from_bytes(read_ifd(nikon,offset,0x89,3,1),"little")
    return af,block,mode,shooting


def verify(row, buffers):
    af,block,mode,shooting=buffers
    info={"FocusMode":mode, "AFInfo2Version":"0402", "AFDetectionMethod":af[4],
          "AFAreaMode":af[5], "AFCoordinatesAvailable":af[7], "FocusResult":af[74],
          "PixelShiftActive":block[12], "ShootingMode":shooting}
    if af[7]:
        info.update(zip(RECT,unpack_from("<6H",af,62)))
    if af[5] in (197,207):
        info["AFPointsUsed"]=af[10:48].hex(" ")
    for tag,raw in info.items():
        other=row.get(tag)
        if isinstance(other,str):
            other=other.strip()
        if other!=raw:
            raise ValueError(f"{tag} raw differs from tool")
    desc=decode(block)
    return desc.values() if desc else EMPTY


def load_index():
    with INDEX.open(encoding="utf-8",newline="") as stream:
        rows=list(csv.DictReader(stream))
    files={r["file"]:r for r in rows}
    if (len(files)!=len(rows) or Counter(k.split('-')[0] for k in files)!=FILE_COUNTS
            or any(Path(k).name!=k for k in files)):
        raise ValueError("Unexpected fixed corpus")
    return files


def pair_name(jpeg):
    if not jpeg.endswith(".jpg"):
        raise ValueError("expected JPEG")
    if jpeg.startswith(("PB-","DKP-")):
        return jpeg.replace("DKP-","DK-").replace(".jpg",".nef")
    return None


def audit(folder, tool, compare=None):
    index=load_index()
    other=sorted(p.name for p in folder.iterdir() if p.suffix.lower() in (".jpg",".nef")
                 and p.name not in index and p.name not in {f"NJ-{i:02}.jpg" for i in range(1,8)})
    if other:
        raise ValueError("Use a dedicated directory with only this study's samples")
    buffers={}
    for name,meta in index.items():
        with (folder/name).open("rb") as f:
            data=f.read(int(meta["bytes"]))
        if sha256(data).hexdigest()!=meta["prefix_sha256"]:
            raise ValueError(name+" prefix digest mismatch")
        buffers[name]=parse(data)
    records=read_tags(tool,folder,TAGS,allow_header_warning=True)
    alt=read_tags(compare,folder,TAGS,allow_header_warning=True) if compare else None
    missing=[]
    neither=[]
    matches=Counter()
    pair_count=0
    for k in index:
        r=records[k]
        if r["Model"]!="NIKON Z5_2" or r["FirmwareVersion"]!="01.00.d1":
            raise ValueError(k+" model or version")
        truth=verify(r,buffers[k])
        values=tuple(r.get(f) for f in FIELDS)
        if values==truth:
            matches["match" if truth!=EMPTY else "empty"]+=1
        elif values==EMPTY:
            missing.append(k)
        else:
            neither.append(k)
        if alt:
            if verify(alt[k],buffers[k])!=truth or tuple(alt[k].get(f) for f in FIELDS)!=truth:
                raise ValueError(k+" alternative failed")
            if any(r.get(tag)!=alt[k].get(tag) for tag in TAGS if tag not in FIELDS):
                raise ValueError(k+" non-burst field changed")
        if not k.endswith(".jpg"):
            continue
        partner=pair_name(k)
        if partner:
            for tag in ("ShutterCount","SubSecDateTimeOriginal","Model","Orientation","LensModel",
                        "FocalLength","LensPositionAbsolute","FocusDistance"):
                if r.get(tag) is None or r[tag]!=records[partner].get(tag):
                    raise ValueError(k+" not a confirmed pair at "+tag)
            if buffers[k]!=buffers[partner]:
                raise ValueError(k+" AF or series block changed")
            pair_count+=1
    counts=Counter()
    bits=Counter()
    afc=[]
    grouped=Counter()
    for k in index:
        if not k.endswith(".jpg"):
            continue
        af,block,mode,shooting=buffers[k]
        r=records[k]
        desc=decode(block)
        counts[mode]+=1
        counts["direct" if af[7] else "bitmap"]+=1
        counts["focus_result_"+str(af[74])]+=1
        key=(k.split("-")[0],mode,af[5],af[7],af[4],r["Orientation"])
        grouped[key]+=1
        bits[f"packed_{int(desc is not None)}_continuous_{shooting&1}_byte12_{block[12]}"]+=1
        if mode=="AF-C":
            afc.append(dict(file=k,mode=mode,area_code=af[5],**{f:r[f] for f in RECT},
                            shot=desc.shot if desc else None,start=desc.start if desc else None,
                            active=block[12],result=af[74],position_code=r["LensPositionAbsolute"]))
    distinct=len(index)-pair_count
    if sum(grouped.values())!=distinct:
        raise ValueError("Not all NEFs paired")
    report={"files":len(index),"paired":pair_count,"exposures":distinct,
            "version":records[next(iter(index))]["ExifToolVersion"],
            "counts":dict(counts),"series_crosstab":dict(bits),"burst_fields_matching":dict(matches),
            "burst_fields_missing":missing,"other_disagreement":neither,
            "alternative_checked":len(index) if alt else 0}
    return report,grouped,afc


def write_table(path,fields,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(fields)
        w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source-dir","exiftool","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--compare",type=Path)
    args=p.parse_args()
    if args.out.exists():
        p.error("Use a new output directory")
    report,groups,afc=audit(args.source_dir,args.exiftool,args.compare)
    args.out.mkdir(parents=True)
    write_table(args.out/"groups.csv",["source","mode","area","direct","method","orientation","n"],
                [(*k,v) for k,v in sorted(groups.items())])
    write_table(args.out/"afc.csv",afc[0].keys(),[r.values() for r in afc])
    text=json.dumps(report,indent=2,sort_keys=True)+"\n"
    (args.out/"summary.json").write_text(text,"utf-8",newline="\n")
    print(text,end="")


if __name__=="__main__":
    main()
