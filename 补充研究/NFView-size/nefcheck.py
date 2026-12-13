"""Read 20 specified NEFs with trusted pinned NFView metadata and imaging functions.

Requires the AF Lab v0.2.0 night-lab directory, the sibling Bitmap-columns,
and locally supplied originals named by archive ID. No downloads or GUI.
"""
from pathlib import Path
import sys, hashlib, math, csv, subprocess, json, statistics, importlib.util, argparse
from replay import module
here=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('checkout',type=Path)
parser.add_argument('lab',type=Path)
parser.add_argument('exiftool',type=Path)
parser.add_argument('out',type=Path)
parser.add_argument('--inputs',type=Path,nargs='+',required=True)
a=parser.parse_args()
output_dir=a.out
if sys.flags.optimize:
    raise ValueError('Run with assertions enabled')
lab=a.lab.resolve(strict=True)
checkout=a.checkout.resolve(strict=True)
m=module(checkout)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
file=checkout/'nfview/imaging.py'
assert hashlib.sha256(file.read_bytes().replace(b'\r\n',b'\n')).hexdigest()=='268d4cbf0ff81a14fefa1a7922064df1b1fcfcb063aac7d6ba6aba4733e7a393'
spec=importlib.util.spec_from_file_location('nf_image',file)
im=importlib.util.module_from_spec(spec)
spec.loader.exec_module(im)
import cv2,PIL,rawpy
print('Pillow',PIL.__version__,'rawpy',rawpy.__version__,'OpenCV',cv2.__version__,flush=True)
def data(p,k):
    with p.open(encoding='utf8',newline='') as f:return {q[k]:q for q in csv.DictReader(f)}
source=data(lab/'examples/afcompat/sources.csv','name')
truth=data(lab/'examples/afcompat/real.csv','name')
indices=data(here.parent/'Bitmap-columns/masks.csv','id')
z5=data(lab/'examples/geometry/photos.csv','id')
dirs=[p.resolve(strict=True) for p in a.inputs]
tools=a.exiftool.resolve(strict=True)
cmd=[str(tools)] if tools.suffix.lower()=='.exe' else ['perl',str(tools)]
files=sorted([next(d/k for d in dirs if (d/k).is_file()) for k in source if k[:4].isdigit() and k.endswith('.NEF')])
assert len(files)==20
for p in files:assert sha(p)==source[p.name]['sha256']
txt=subprocess.run([*cmd,'-config','','-n','-j','-FileName','-Orientation','-CropHiSpeed','-CropArea',*files],capture_output=True,check=True)
arr={r['FileName']:r for r in json.loads(txt.stdout)}
rows=[]
record=[]
for path in files:
    row=arr[path.name]
    tag=truth[path.name]
    body=tag['model']
    assert row['Orientation']==1, row
    W,H,xbase,ybase=(6048,4032,8,4) if body=='Z5_2' else (5568,3712,16,8)
    mode,fw,fh,cw,ch,ox,oy=map(int,row['CropHiSpeed'].split())
    left,top,w,h=map(int,row['CropArea'].split())
    ox,oy=ox+left-xbase,oy+top-ybase
    assert (ox,oy)==((W-w)//2,(H-h)//2)
    if body=='Z5_2':
        held=z5[path.stem]
        assert [w,h,ox,oy]==[int(held[k]) for k in ['w','h','fx_dx','fx_dy']]
        ref=[(W/2+(i%23-11)*260,H/2+(i//23-6)*286,260,286)for i in map(int,indices[path.name]['indices'].split())]
    else:
        assert [W,H]==[int(tag[k]) for k in ['AFImageWidth','AFImageHeight']]
        ref=[tuple(int(tag[k]) for k in ['AFAreaXPosition','AFAreaYPosition','AFAreaWidth','AFAreaHeight'])]
    try:
        pixels,source_label=im.full_image_for(path)
        ph,pw=pixels.shape[:2];del pixels
    except Exception as e:
        print(path.name,'NO PIXELS',type(e).__name__,str(e)[:60],flush=True)
        continue
    meta=m.read_photo_metadata(path)
    assert meta['model']=='NIKON '+body and int(meta.get('orientation') or 1)==1
    boxes,note=m.recorded_focus_boxes(path,(pw,ph),meta=meta)
    print(path.name,'expected',w,h,'got',pw,ph,source_label,'areas',len(ref),len(boxes),flush=True)
    if len(ref)!=len(boxes) or (pw,ph)!=(w,h):continue
    label='native' if (w,h)==(W,H) else ('square' if w==h else 'wide' if w==W else 'DX')
    err=[]
    for j,((x,y,bw,bh),(l,t,r,b)) in enumerate(zip(ref,boxes)):
        a,c=(l+r)*w/2,(t+b)*h/2
        a_w,a_h=(r-l)*w,(b-t)*h
        # One reference keeps the exact same grid or rectangle before sensor crop.
        # The alternate reference scales the full frame. Both are hypotheses.
        rect=[max(0,x-bw/2-ox),max(0,y-bh/2-oy),min(w,x+bw/2-ox),min(h,y+bh/2-oy)]
        if rect[0]>=rect[2] or rect[1]>=rect[3]:raise ValueError('wholly outside '+path.name)
        cx,cy=(rect[0]+rect[2])/2,(rect[1]+rect[3])/2
        X,Y=x*w/W,y*h/H
        e=math.hypot(cx-a,cy-c)
        err.append(e)
        record.append(dict(id=path.stem,body=body,layout=label,index=j,center_x=a,center_y=c,box_w=a_w,box_h=a_h,
                           crop_x=cx,crop_y=cy,crop_w=rect[2]-rect[0],crop_h=rect[3]-rect[1],center_difference=e,
                           scale_x=X,scale_y=Y,scale_distance=math.hypot(X-a,Y-c)))
    rows.append(dict(id=path.stem,body=body,layout=label,rx=ox,ry=oy,w=w,h=h,fields=len(ref),source=source_label,median=statistics.median(err),peak=max(err)))
    assert sha(path)==source[path.name]['sha256']
for p in files:assert sha(p)==source[p.name]['sha256']
if len(rows)!=20 or len(record)!=296:raise ValueError('incomplete input or changed decoding behavior')
run=output_dir
run.mkdir(parents=True,exist_ok=False)
for name,d in [('frames',rows),('records',record)]:
    if d:
        with (run/(name+'.csv')).open('x',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(d[0]),lineterminator='\n');w.writeheader();w.writerows(d)
print(len(rows),len(record))
