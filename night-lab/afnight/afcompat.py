"""Offline Nikon AFInfo2 0402 interoperability fixtures.

The reference is structural. No focus, tracking, or image quality inference.
Generate blank JPEG containers for parser tests with Pillow. The optional real
pass accepts only whole files matching the manifest. No network or exif writes.
"""
from pathlib import Path
import argparse, csv, hashlib, json, re, subprocess, tempfile
from collections import Counter
from struct import pack, pack_into, unpack_from

SHAPE={"Z5_2":(13,23),"Z50_2":(11,21)}
FIELDS="AFImageWidth AFImageHeight AFAreaXPosition AFAreaYPosition AFAreaWidth AFAreaHeight".split()
EXTRA="AFDetectionMethod AFAreaMode AFCoordinatesAvailable FocusResult".split()
TAGS=["FileName","Model","ExifToolVersion","AFInfo2Version","AFPointsUsed","Error","Warning"]+[k+"#" for k in EXTRA+FIELDS]


def bitmap(model,i,mode=197):
    """One bit, little bit first. No simulated subject or inferred primary point."""
    rows,cols=SHAPE[model]
    if not 0<=i<rows*cols or mode not in (197,207):raise ValueError("Unsupported point or mode")
    data=bytearray(80)
    data[:4]=b"0402"
    data[4]=2
    data[5]=mode
    data[10+i//8]=1<<(i%8)
    data[74]=1
    return bytes(data)


def rectangle(model,result,mode):
    if result not in (0,1) or mode not in (193,197,207):raise ValueError("Invalid direct case")
    data=bytearray(80)
    data[:4]=b"0402"
    data[4]=2
    data[5]=mode
    data[7]=1
    geom={"Z5_2":(6048,4032,2913,1778,196,242),
          "Z50_2":(5568,3712,2661,1597,168,218)}[model]
    pack_into("<6H",data,62,*geom)
    data[74]=result
    return bytes(data)


def toy_cases():
    for model,(rows,cols) in SHAPE.items():
        for i in range(rows*cols):
            yield model+f"_p{i:03}.jpg",model,bitmap(model,i)
        for r in (0,1):
            for mode in (193,197,207):
                yield model+f"_x{mode}_{r}.jpg",model,rectangle(model,r,mode)
    # Same block and version, same bit (22), different body strings.
    for model in SHAPE:
        yield model+"_twin.jpg",model,bitmap(model,22,207)
    yield "D750_old.jpg","D750",b"0100"+bytes([0,9,1,1,1])+bytes(21)


def jpeg(path,model,block):
    from PIL import Image
    # Explicit UNDEFINED for MakerNote, not the default TIFF BYTE in some libraries.
    mn=b"Nikon\0\2\x11\0\0II*\0"+pack("<IHHHIII",8,1,0xb7,7,len(block),26,0)+block
    make=b"NIKON CORPORATION\0"
    model=("NIKON "+model).encode("ascii")+b"\0"
    tag=pack("<HHII",0x10f,2,len(make),50)+pack("<HHII",0x110,2,len(model),50+len(make))
    desc=make+model+bytes((len(make)+len(model))%2)
    pos=50+len(desc)
    tag+=pack("<HHII",0x8769,4,1,pos)
    app=b"Exif\0\0II*\0"+pack("<IH",8,3)+tag+bytes(4)+desc
    app+=pack("<HHHIII",1,0x927c,7,len(mn),pos+18,0)+mn
    Image.new("L",(16,16),127).save(path,exif=app)


def parse(model,data):
    """Only the two 0402 layouts + field combinations used here, fail closed."""
    if model not in SHAPE or len(data)!=80 or data[:4]!=b"0402":
        raise ValueError("Not the tested version, body and length")
    mode,flag,result=data[5],data[7],data[74]
    rows,cols=SHAPE[model]
    if flag not in (0,1) or result not in (0,1):
        raise ValueError("Out-of-sample availability/result")
    total=rows*cols
    rawbits=int.from_bytes(data[10:10+(total+7)//8],"little")
    if rawbits>>total:raise ValueError("Nonempty padding")
    points=",".join(chr(65+i//cols)+str(i%cols+1) for i in range(total) if rawbits>>i&1)
    geometry=unpack_from("<6H",data,62)
    if flag:
        w,h,x,y,bw,bh=geometry
        if not (0<=x<w and 0<=y<h and 0<bw<=w and 0<bh<=h) or points:
            raise ValueError("Unexpected direct combination")
    elif mode not in (197,207) or any(geometry) or not points:
        raise ValueError("Unexpected bitmap combination")
    return dict(zip(EXTRA+FIELDS,[data[4],mode,flag,result]+[v if flag else None for v in geometry]),
                AFPointsUsed=points)


def from_tags(tags):
    if tags.get("AFInfo2Version")!="0402":raise ValueError("Unexpected output version")
    points=tags.get("AFPointsUsed","")
    if points=="(none)":points=""
    return {**{k:tags.get(k) for k in EXTRA+FIELDS},"AFPointsUsed":points}


def metadata(exe,files):
    prefix=[str(exe)] if exe.suffix.lower()==".exe" else ["perl",str(exe)]
    p=subprocess.run([*prefix,"-config","","-j",*["-"+t for t in TAGS],*files],
                     timeout=180,check=True,capture_output=True)
    result={}
    for item in json.loads(p.stdout):
        key=item["FileName"]
        if key in result or any(k in item for k in ["Warning","Error"]):
            raise ValueError("ExifTool warning or duplicate: "+key)
        result[key]=item
    if set(result)!={f.name for f in files}:raise ValueError("Input mismatch")
    return result


def exiv(exe,files):
    """Use only documented raw tag output. All manifest filenames are distinct ASCII."""
    if len({p.name for p in files})!=len(files):raise ValueError("Duplicate name")
    byname={p.name:[] for p in files}
    args=[str(exe),"-PEkycv","-g","Nikon3.AFInfo2","-g","NikonAf2"]
    p=subprocess.run([*args,*files],check=True,capture_output=True,timeout=180)
    if p.stderr.strip():raise ValueError("Exiv2 diagnostics: "+p.stderr.decode(errors="replace")[:160])
    for line in p.stdout.decode("utf8").splitlines():
        match=re.fullmatch(r"(.*?)(Exif\.Nikon\S+)\s+\S+\s+(\d+)\s+(.+)",line)
        if not match:raise ValueError("Unknown Exiv2 format")
        key=Path(match[1].rstrip()).name if len(files)>1 else files[0].name
        byname[key].append((match[2],int(match[3]),match[4].strip()))
    return byname


def original_block(path):
    # The Exif TIFF and the Nikon TIFF have independent byte orders.
    def order(raw):
        if raw[:4]==b"II*\0":return "<"
        if raw[:4]==b"MM\0*":return ">"
        raise ValueError("Unknown TIFF order")
    def ifd(raw,key,kind):
        if len(raw)<8:raise ValueError("Missing TIFF header")
        start=unpack_from(order(raw)+"I",raw,4)[0]
        return entry(raw,start,key,kind)
    def entry(raw,start,key,kind):
        endian=order(raw)
        if start<8 or start+2>len(raw):raise ValueError("Invalid directory")
        size=unpack_from(endian+"H",raw,start)[0]
        found=[]
        if start<8 or start+6+12*size>len(raw):raise ValueError("Invalid directory")
        for j in range(size):
            at=start+2+12*j
            tag,typ,n,off=unpack_from(endian+"HHII",raw,at)
            if key!=tag:continue
            if typ!=kind or n<1:raise ValueError("Unexpected type")
            if typ==4 and n==1:
                found.append(off)
                continue
            if typ!=7 or n<5 or off+n>len(raw):raise ValueError("Unexpected range")
            found.append(raw[off:off+n])
        if len(found)!=1:raise ValueError("Expected one tag")
        return found[0]
    raw=path.read_bytes()
    if raw.startswith(b"\xff\xd8"):
        start=2
        if raw[start:start+2]==b"\xff\xe0":
            start+=2+int.from_bytes(raw[start+2:start+4],"big")
        if raw[start:start+2]!=b"\xff\xe1" or raw[start+4:start+10]!=b"Exif\0\0":
            raise ValueError("First APP1 required")
        end=start+2+int.from_bytes(raw[start+2:start+4],"big")
        if end>len(raw):raise ValueError("Truncated APP1")
        raw=raw[start+10:end]
    mn=entry(raw,ifd(raw,0x8769,4),0x927c,7)
    if mn[:7]!=b"Nikon\0\2":raise ValueError("Nikon type 3 required")
    return ifd(mn[10:],0xb7,7)

def check(name,model,block,obs,lines):
    if obs["Model"]!="NIKON "+model or block[:4].decode()!=obs.get("AFInfo2Version"):
        raise ValueError("Body or AF version mismatch: "+name)
    named=[k[0] for k in lines if k[0].startswith("Exif.NikonAf2.")]
    blobs=[k for k in lines if k[0]=="Exif.Nikon3.AFInfo2"]
    if model=="D750":
        if ("Exif.NikonAf2.Version" not in named or "Exif.NikonAf2.AFPointsUsed" not in named or
                blobs or block[:4]!=b"0100" or len(block)!=30):
            raise ValueError("Legacy positive control failed")
        kind="control"
        ref={}
    else:
        if len(blobs)!=1 or named or blobs[0][1]!=len(block) or bytes(map(int,blobs[0][2].split()))!=block:
            raise ValueError("Exiv2 differs from the raw-only baseline for "+name)
        ref=parse(model,block)
        if ref!=from_tags(obs):
            raise ValueError((name,ref,from_tags(obs)))
        kind="direct" if ref["AFCoordinatesAvailable"] else "bitmap"
    return dict(name=name,model=model,layout=block[:4].decode(),branch=kind,
                exiv2_named=len(named),exiv2_exact_block=len(blobs),
                **{k:ref.get(k) for k in EXTRA+FIELDS+["AFPointsUsed"]})


def batch(exiv2,exiftool,cases):
    rows=[]
    versions=set()
    for start in range(0,len(cases),25):
        part=cases[start:start+25]
        files=[case[0] for case in part]
        tool=metadata(exiftool,files)
        iv=exiv(exiv2,files)
        for path,model,block in part:
            got=original_block(path)
            if block is not None and got!=block:raise ValueError("Round trip failed")
            name=path.name
            versions.add(tool[name]["ExifToolVersion"])
            rows.append(check(name,model,got,tool[name],iv[name]))
    if len(versions)!=1:raise ValueError("Expected one ExifTool")
    return rows,versions.pop()


def private_inputs(source,dirs):
    with source.open(encoding="utf8",newline="") as f:manifest=list(csv.DictReader(f))
    result=[]
    for row in manifest:
        name=row["name"]
        if not re.fullmatch(r"[\w-]+\.(jpg|nef)",name,re.I|re.ASCII):raise ValueError(name)
        options=[d/name for d in dirs if (d/name).is_file()]
        if len(options)!=1:raise ValueError("Expected one file: "+name)
        p=options[0]
        if p.stat().st_size!=int(row["bytes"]) or hashlib.sha256(p.read_bytes()).hexdigest()!=row["sha256"]:
            raise ValueError("Source changed: "+name)
        result.append((p,row["model"],None))
    return result


def write(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exiv2",type=Path,required=True)
    p.add_argument("--exiftool",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--manifest",type=Path)
    p.add_argument("--inputs",type=Path,nargs="+")
    p.add_argument("--save-fixtures",action="store_true",help="Also keep synthetic blank JPEGs under --out")
    a=p.parse_args()
    if bool(a.manifest)!=bool(a.inputs):p.error("Supply both --manifest and --inputs, or neither")
    e,t=a.exiv2.resolve(strict=True),a.exiftool.resolve(strict=True)
    ver=subprocess.run([str(e),"-V"],check=True,capture_output=True).stdout.decode().splitlines()[0]
    actual=private_inputs(a.manifest,a.inputs) if a.inputs else None
    a.out.mkdir(parents=True,exist_ok=False)
    summary={"exiv2":ver}
    def run(key,cases):
        rows,version=batch(e,t,cases)
        write(a.out/(key+".csv"),rows)
        if summary.setdefault("exiftool",version)!=version:raise ValueError("Tool version changed")
        summary[key]=dict(sorted(Counter(x["model"]+"/"+x["branch"] for x in rows).items()))
    with tempfile.TemporaryDirectory(dir=a.out,prefix="work-") as tmp:
        folder=a.out/"fixtures" if a.save_fixtures else Path(tmp)
        if a.save_fixtures:folder.mkdir()
        items=[]
        for name,model,block in toy_cases():
            jpeg(folder/name,model,block)
            items.append((folder/name,model,block))
        run("synthetic",items)
    if actual:run("real",actual)
    msg=json.dumps(summary,indent=2,ensure_ascii=False,sort_keys=True)
    (a.out/"summary.json").write_text(msg+"\n",encoding="utf8",newline="\n")
    print(msg)


if __name__=="__main__":main()
