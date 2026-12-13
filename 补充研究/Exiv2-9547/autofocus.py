"""Conservative, local AFInfo2 0402 reader for two tested Nikon bodies.

Treats the old Exiv2 block and one specific PR representation as alternatives.
Only emits normalized AF fields. The labels are a downstream interpretation.
Python 3.11+, no dependencies beyond the Exiv2 CLI.
"""
from pathlib import Path
from struct import unpack_from
import argparse, json, subprocess

PREFIX = 'Exif.NikonAf24.'
RAW = 'Exif.Nikon3.AFInfo2'
MODEL = 'Exif.Image.Model'
ORDER = 'Exif.MakerNote.ByteOrder'
GEOMETRY = 'AFImageWidth AFImageHeight AFAreaXPosition AFAreaYPosition AFAreaWidth AFAreaHeight'.split()
SHAPE = {'NIKON Z5_2': (13,23), 'NIKON Z50_2': (11,21)}


def ensure(test, why):
    if not test:
        raise ValueError(why)


def bytes_value(v, n):
    data = bytes(map(int,v.split()))
    ensure(len(data)==n, 'unrecognized field length')
    return data


def parse(tags):
    model = tags.get(MODEL)
    ensure(model in SHAPE, 'untested model')
    endian = {'II':'<','MM':'>'}.get(tags.get(ORDER))
    ensure(endian, 'MakerNote byte order missing')
    named = {k[len(PREFIX):]:v for k,v in tags.items() if k.startswith(PREFIX)}
    ensure((RAW in tags) != bool(named), 'expected either an AFInfo2 block or NikonAf24 fields')
    if RAW in tags:
        b = bytes_value(tags[RAW],80)
        version = b[:4]
        detection,mode,available,result = b[4],b[5],b[7],b[74]
        geometry = unpack_from(endian+'6H',b,62)
        span = b[8:62]
    else:
        version = bytes_value(named['Version'],4)
        detection,mode,available,result = (int(named[k]) for k in (
            'AFDetectionMethod','AFAreaMode','AFCoordinatesAvailable','FocusResult'))
        geometry = tuple(int(named[k]) for k in GEOMETRY)
        # These anonymous field names reflect the tested commit, not a stable ABI.
        span = bytes_value(named['0x0008'],54)
        bytes_value(named['0x0006'],1)
        bytes_value(named['0x004b'],5)
    ensure(version==b'0402', 'expected 0402')
    ensure(available in (0,1) and result in (0,1), 'untested flags')
    ensure((detection,mode,available) in ((1,195,1),(2,193,1),(2,197,1),(2,207,1),
                                         (2,197,0),(2,207,0)), 'untested field combination')
    rows,cols = SHAPE[model]
    count = rows*cols
    mask = int.from_bytes(span[2:2+(count+7)//8],'little')
    ensure(mask < 2**count,'nonzero padding')
    output = {'model':model, 'version':'0402','detectionCode':detection,
              'areaModeCode':mode,'coordinatesAvailable':available,'resultCode':result}
    if available:
        w,h,x,y,bw,bh = geometry
        ensure(not mask and 0<=x<w and 0<=y<h and 0<bw<=w and 0<bh<=h,
               'mixed data or unfamiliar coordinate canvas')
        output.update(canvas=[w,h],center=[x,y],size=[bw,bh])
    else:
        ensure(mode in (197,207) and mask and not any(geometry), 'untested bitmap pattern')
        output.update(gridRows=rows,gridColumns=cols,
                      inferredPointLabels=[chr(65+i//cols)+str(1+i%cols)
                                           for i in range(count) if mask>>i&1])
    return output


def read(exe,path):
    # One file per process avoids dependence on CLI filename prefixes.
    args = [str(exe),'-u','-Pkv']
    for key in [MODEL,ORDER,RAW,PREFIX]:
        args += ['-g',key]
    proc = subprocess.run([*args,str(path.resolve(strict=True))],timeout=60,capture_output=True)
    diagnostics = proc.stderr.decode('utf8',errors='replace').splitlines()
    ensure(proc.returncode==0,'Exiv2 returned a failure status')
    ensure(diagnostics in ([],['Warning: XMP toolkit support not compiled in.',
                                'Warning: Failed to decode XMP metadata.']), 'unexpected Exiv2 warning')
    tags = {}
    for line in proc.stdout.decode('utf-8').splitlines():
        key,value = line.split(maxsplit=1)
        ensure(key not in tags,'duplicate field')
        tags[key] = value.strip()
    return parse(tags),diagnostics


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('exiv2',type=Path)
    p.add_argument('file',type=Path)
    args = p.parse_args()
    try:
        fields,diagnostics = read(args.exiv2.resolve(strict=True),args.file)
    except (ValueError,KeyError,OSError,subprocess.SubprocessError) as error:
        p.exit(2,'No AF report. '+str(error)+'\n')
    if diagnostics:
        fields['diagnostics'] = diagnostics
    print(json.dumps(fields,indent=2))


if __name__=='__main__':
    main()
