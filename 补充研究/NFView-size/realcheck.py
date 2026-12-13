"""Optional local replay of all seven file hashes. Supply one pinned checkout per run."""
import argparse, csv, hashlib
from pathlib import Path
from PIL import Image
from replay import module

HERE = Path(__file__).resolve().parent


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def inputs(name):
    with name.open(encoding='utf8',newline='') as f:
        return {row['id']:row for row in csv.DictReader(f)}


def center(i,orient):
    x,y=2784+260*(i%21-10),1856+286*(i//21-5)
    return {1:(x,y),6:(3712-y,x),8:(y,5568-x)}[orient]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--beta',action='store_true')
    a=parser.parse_args()
    m=module(a.checkout.resolve(strict=True),a.beta)
    files=inputs(HERE/'real.csv')
    masks=inputs(HERE.parent/'Bitmap-columns/masks.csv')
    direct=inputs(HERE.parent/'Bitmap-columns/direct.csv')
    lengths={int(r['file_bytes']) for r in files.values()}
    disk={digest(p):p for p in a.folder.iterdir() if p.is_file() and not p.is_symlink()
          and p.suffix.lower() in ('.jpg','.jpeg') and p.stat().st_size in lengths}
    count=0
    worst=0
    for key,ref in files.items():
        p=disk[ref['sha256']]
        orient=int(ref['orientation'])
        with Image.open(p) as im:
            if im.size!=(5568,3712) or im.getexif().get(274,1)!=orient:
                raise ValueError('dimensions or orientation')
        w,h=(5568,3712) if orient==1 else (3712,5568)
        if int(ref['coords_available']):
            src=direct[key]
            expected=[tuple(map(int,src['geometry'].split()[2:4]))]
        else:
            src=masks[key]
            expected=[] if a.beta else [center(i,orient) for i in map(int,src['indices'].split())]
        if src['image_sha256']!=ref['sha256']:
            raise ValueError('control files disagree')
        boxes,_=m.recorded_focus_boxes(p,(w,h))
        if len(boxes)!=int(ref['beta_boxes' if a.beta else 'dev_boxes']) or len(boxes)!=len(expected):
            raise ValueError('unexpected box count for '+key)
        for (l,t,r,b),(x,y) in zip(boxes,expected):
            worst=max(worst,abs(w*(l+r)/2-x),abs(h*(t+b)/2-y))
        if not a.beta and expected[0]!=(float(ref['dev_x']),float(ref['dev_y'])):
            raise ValueError('first center')
        if digest(p)!=ref['sha256']:
            raise ValueError('input changed')
        count+=len(boxes)
        print(key,len(boxes))
    if count!=(1 if a.beta else 245) or worst>=1e-8:
        raise ValueError((count,worst))
    print('PASS',count,'centers, maximum axis error',worst,'px')


if __name__=='__main__':
    main()
