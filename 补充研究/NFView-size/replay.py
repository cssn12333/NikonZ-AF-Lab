"""Test the NFView metadata module only, offline, on generated blank JPEGs.
Requires a trusted pinned source checkout, ExifRead 3.5.1 and Pillow.
Does not start the application or open any user images.
"""
import argparse, ast, csv, hashlib, importlib.util, math, struct, sys, tempfile, types
from pathlib import Path
from PIL import Image, ImageOps

REV = '332209d8bdc03e64fa86305ed67d57761ce2e012'
SOURCES = {
    'metadata.py':'eefbab6875ccb0f86283d601be8e5c8e25c0330f7b2a3bc945254ec4bcd708c5',
    'resources.py':'4623d149ed1bf8455926be22ee48a906207a6ba2fc85e91deeeda9910ad52705',
}
# Candidate geometry follows the tested revision. The experiment concerns mapping only.
SIZES = {
    'Z50_2':(21,11,[(5568,3712),(4176,2784),(2784,1856)]),
    'Z5_2':(23,13,[(6048,4032),(4528,3024),(3024,2016)]),
}


def module(checkout, beta=False):
    folder = checkout/'nfview'
    sources = {
        'metadata.py':'7b16e1cefa58151b4e506b34bbe747f37cc96395c4eadd35643ea3867662bde0',
        'resources.py':'825702490adbc7b1acb1a9839830ed3d0229d91ca8e02dfb8a3a5e820e52bb2b',
    } if beta else SOURCES
    for name,digest in sources.items():
        if hashlib.sha256((folder/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=digest:
            raise ValueError('Use NFView Beta 4' if beta else 'Use NFView source revision '+REV)
    tree = ast.parse((folder/'resources.py').read_text('utf8'))
    value, = [n.value for n in tree.body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)=='RAW_EXTENSIONS']
    # No UI, icons, settings, or application initialization.
    stub = types.ModuleType('nfview.resources')
    stub.RAW_EXTENSIONS = ast.literal_eval(value)
    sys.modules['nfview.resources'] = stub
    spec = importlib.util.spec_from_file_location('nf_metadata',folder/'metadata.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def header(body,record):
    def one(tag,position,content):
        return struct.pack('<HHHIII',1,tag,7,len(content),position,0)+content
    tiff = b'II*\0'+struct.pack('<I',8)
    mn = b'Nikon\0\2\x11\0\0'+tiff+one(0xb7,26,record)
    make,model = b'NIKON CORPORATION\0',('NIKON '+body).encode('ascii')+b'\0'
    text = make+model+bytes((len(make)+len(model))%2)
    pos = 50+len(text)
    tags = [(271,2,len(make),50),(272,2,len(model),50+len(make)),(34665,4,1,pos)]
    directory = b''.join(struct.pack('<HHII',*q) for q in tags)
    return b'Exif\0\0'+tiff+struct.pack('<H',3)+directory+bytes(4)+text+one(37500,pos+18,mn)


def block(body,mode,place):
    cols,rows,sizes = SIZES[body]
    width,height = sizes[0]
    col,row = {'center':(cols//2,rows//2),'edge':(0,rows//2),
               'off':(12,2) if body=='Z50_2' else (15,3)}[place]
    x,y = width//2+(col-cols//2)*260, height//2+(row-rows//2)*286
    b = bytearray(80)
    b[:6] = b'0402'+bytes([2,197])
    if mode=='direct':
        b[7]=1
        struct.pack_into('<6H',b,62,width,height,x,y,260,286)
    else:
        i=row*cols+col
        b[10+i//8]=1<<(i%8)
    b[74]=1
    return bytes(b),x,y


def run(m,path,body,mode,place,label,size):
    W,H = SIZES[body][2][0]
    b,x,y = block(body,mode,place)
    jpeg = path/(body+'-'+mode+'-'+place+'-'+label+'.jpg')
    with Image.new('L',size,127) as blank:
        blank.save(jpeg,exif=header(body,b))
    with Image.open(jpeg) as im:
        actual = ImageOps.exif_transpose(im).size
    meta = m.read_photo_metadata(jpeg)
    if actual!=size or meta.get('af_info2')!=b or meta.get('model')!='NIKON '+body:
        raise ValueError('unexpected fixture metadata')
    boxes,note = m.recorded_focus_boxes(jpeg,actual,meta=meta)
    w,h = size
    if label=='DX-crop':
        # Positive control only. Here the external ground truth *is* a central crop.
        ref_x,ref_y = x-(W-w)/2,y-(H-h)/2
        present = 0<=ref_x<w and 0<=ref_y<h
    else:
        # The generated L/M/S inputs represent the same whole image area.
        ref_x,ref_y = x*w/W,y*h/H
        present = True
    ref_w,ref_h = (260,286) if label=='DX-crop' else (260*w/W,286*h/H)
    X=Y=err=actual_w=actual_h=''
    if len(boxes)>1:
        raise ValueError('multiple output boxes')
    if boxes:
        l,t,r,base = boxes[0]
        X,Y = (l+r)*w/2,(t+base)*h/2
        err = math.hypot(X-ref_x,Y-ref_y)
        actual_w,actual_h = (r-l)*w,(base-t)*h
    status = ('missing' if present else 'outside') if not boxes else (
        'unexpected' if not present else 'offset' if err>1e-7 else 'aligned')
    size_status = 'no-box' if not boxes else (
        'changed' if max(abs(actual_w-ref_w),abs(actual_h-ref_h))>1e-7 else 'aligned')
    def clean(v):
        return round(v,6) if v!='' else ''
    return dict(body=body,mode=mode,point=place,scenario=label,w=w,h=h,
                compare_x=clean(ref_x),compare_y=clean(ref_y),actual_x=clean(X),actual_y=clean(Y),
                error_output_px=clean(err),status=status,compare_w=clean(ref_w),compare_h=clean(ref_h),
                actual_w=clean(actual_w),actual_h=clean(actual_h),size_status=size_status)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    parser.add_argument('out',type=Path)
    a=parser.parse_args()
    m=module(a.checkout.resolve(strict=True))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='size-',dir=Path.cwd()) as scratch:
        for body,(_,__,sizes) in SIZES.items():
            cases=list(zip(('L','M','S'),sizes))
            if body=='Z5_2':
                cases.append(('DX-crop',(3984,2656)))
            for mode in ('bitmap','direct'):
                for place in ('center','off','edge'):
                    for label,size in cases:
                        rows.append(run(m,Path(scratch),body,mode,place,label,size))
    with a.out.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print(len(rows),'synthetic cases')


if __name__=='__main__':
    main()
