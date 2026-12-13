"""Optional local verification of 19 masks and one rectangular control.
No network. Requires AF Lab v0.2.0, Exiv2-9547 supplement and the two external tools.
Find the required originals by length and SHA-256 in explicitly supplied directories.
"""
import argparse,csv,hashlib,sys
from pathlib import Path
from columns import load,HERE


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lab',type=Path,required=True,help='night-lab directory')
    p.add_argument('--reader',type=Path,default=HERE.parent/'Exiv2-9547')
    p.add_argument('--exiftool',type=Path,required=True,help='ExifTool 13.68 .exe or Perl script')
    p.add_argument('--exiv2',type=Path,required=True)
    p.add_argument('--inputs',type=Path,nargs='+',required=True)
    a=p.parse_args()
    sys.path[:0]=[str(x.resolve(strict=True)) for x in (a.lab,a.reader)]
    from afnight import afcompat as af
    import autofocus
    tool=a.exiftool.resolve(strict=True)
    exe=a.exiv2.resolve(strict=True)
    rows=load(HERE/'masks.csv')
    with (HERE/'direct.csv').open(encoding='utf8',newline='') as f:
        direct,=csv.DictReader(f)
    entries=rows+[direct]
    sizes={int(r['image_bytes']) for r in entries}
    lookup={r['image_sha256']:r for r in entries}
    found={}
    for folder in a.inputs:
        for path in folder.iterdir():
            if (not path.is_symlink() and path.is_file() and path.suffix.lower() in ('.nef','.jpg','.jpeg')
                    and path.stat().st_size in sizes):
                key=sha(path)
                if key in lookup:
                    found[key]=path.resolve()
    if found.keys()!=lookup.keys():
        raise ValueError('Required checksums not found for '+str([v['id'] for k,v in lookup.items() if k not in found]))
    labels=0
    for key,row in lookup.items():
        path=found[key]
        b=af.original_block(path)
        if hashlib.sha256(b).hexdigest()!=row['afinfo2_sha256']:
            raise ValueError(row['id']+' block hash')
        if (len(b),b[:4],b[4],b[5],b[74])!=(80,b'0402',2,197,1):
            raise ValueError(row['id']+' scope')
        exif=af.metadata(tool,[path])[path.name]
        model=row['model']
        if (exif['ExifToolVersion']!=13.68 or exif['Model']!='NIKON '+model or
                af.from_tags(exif)!=af.parse(model,b)):
            raise ValueError(row['id']+' ExifTool')
        got,diagnostics=autofocus.read(exe,path)
        if (got['model']!=exif['Model'] or got['detectionCode']!=b[4] or got['areaModeCode']!=b[5]
                or got['coordinatesAvailable']!=b[7] or got['resultCode']!=b[74]):
            raise ValueError(row['id']+' flags')
        if row is direct:
            if b[7]!=1 or 'inferredPointLabels' in got or got['canvas']+got['center']+got['size']!=list(
                    map(int,row['geometry'].split())) or [exif[k] for k in af.FIELDS]!=list(map(int,row['geometry'].split())):
                raise ValueError('rectangle')
        else:
            inds=tuple(i for i in range(304) if b[10+i//8]>>(i%8)&1)
            if b[7] or row['indices']!=inds or 'center' in got or (
                    ','.join(got['inferredPointLabels'])!=exif['AFPointsUsed']):
                raise ValueError(row['id']+' bitmap')
            labels+=len(inds)
        if sha(path)!=key:
            raise ValueError('input changed')
        print(row['id'],'OK',len(diagnostics),'XMP warnings',flush=True)
    print(len(rows),'masks',labels,'labels, one direct control')


if __name__=='__main__':
    main()
