"""Offline comparison of two pinned Exiv2 builds. Python 3.11+, no third party imports.

Exercises 16 generated EXV metadata files only. The main bitmap observation
is specific to this revision's '-u' CLI representation, not an interface promise.
"""
from pathlib import Path
from struct import pack, unpack_from
from itertools import product
import argparse, hashlib, subprocess, tempfile

GEOMETRY = 'AFImageWidth AFImageHeight AFAreaXPosition AFAreaYPosition AFAreaWidth AFAreaHeight'.split()
TAG = 'Exif.NikonAf24.'
RAW = 'Exif.Nikon3.AFInfo2'
MODEL = 'Exif.Image.Model'
VERSION = b'0402'
SHAPE = {'NIKON Z5_2': (13,23), 'NIKON Z50_2': (11,21)}
XMP = ('Warning: XMP toolkit support not compiled in.', 'Warning: Failed to decode XMP metadata.')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def shot(model, direct, result, order):
    b = bytearray(80)
    b[:8] = VERSION + bytes((2,207,0,int(direct)))
    if direct:
        require(model == 'NIKON Z50_2', 'direct fixture')
        b[62:74] = pack(order+'6H',5568,3712,2661,1597,168,218)
    else:
        b[12] = 64   # bit 22 starting at byte 10
    b[74] = result
    return bytes(b)


def exv(model, b, inner, outer):
    # Exercise independent TIFF byte orders. All fixtures are 80 bytes for AFInfo2.
    def tiff(order):
        return {'<':b'II','>':b'MM'}[order] + pack(order+'HI',42,8)
    def one(order, key, value, value_at):
        return pack(order+'HHHIII',1,key,7,len(value),value_at,0) + value
    body = b'Nikon\0\2\x11\0\0' + tiff(inner) + one(inner,0xb7,b,26)
    make, camera = b'NIKON CORPORATION\0', model.encode('ascii')+b'\0'
    text = make + camera + bytes((len(make)+len(camera))%2)
    offset = 50+len(text)
    directory = pack(outer+'H',3)
    for tag, typ, n, addr in ((271,2,len(make),50),(272,2,len(camera),50+len(make)),(34665,4,1,offset)):
        directory += pack(outer+'HHII',tag,typ,n,addr)
    exif = b'Exif\0\0'+tiff(outer)+directory+bytes(4)+text+one(outer,37500,body,offset+18)
    return b'\xff\x01Exiv2\xff\xe1' + pack('>H',2+len(exif)) + exif + b'\xff\xd9'


def read(exe, files, allow_xmp=False):
    args = [str(exe),'-u','-Pkv','-g','Exif.Image.Model','-g','Exif.MakerNote.ByteOrder','-g','NikonAf','-g','Nikon3.AFInfo2']
    require(len(set(x.name for x in files)) == len(files), 'duplicate name')
    out = {x.name:{} for x in files}
    warnings = 0
    for i in range(0,len(files),20):
        subset = files[i:i+20]
        p = subprocess.run([*args,*subset],capture_output=True,timeout=90)
        err = p.stderr.decode('utf-8',errors='replace').splitlines()
        require(not p.returncode and (not err or allow_xmp and tuple(err)==XMP*len(subset)),
                (exe.name,p.returncode,err[:4]))
        warnings += len(err)
        for row in p.stdout.decode('utf-8').splitlines():
            if len(subset) > 1:
                prefix, middle, rest = row.rpartition('  Exif.')
                require(bool(middle), 'missing path')
                name = Path(prefix.rstrip()).name
                row = 'Exif.'+rest
            else:
                name = subset[0].name
            key, value = row.split(maxsplit=1)
            require(key not in out[name], (name, key, 'duplicate'))
            out[name][key] = value.strip()
    return out, warnings


def octets(value):
    return bytes(map(int,value.split()))


def points(model, span):
    """Model-aware labels on the tested bitmap cases only. No primary point."""
    r,c = SHAPE[model]
    n = r*c
    require(len(span)==54, 'expected [8,62)')
    bits = int.from_bytes(span[2:2+(n+7)//8], 'little')
    require(0<bits<2**n, 'unexpected mask or padding')
    return ','.join(chr(65+i//c)+str(1+i%c) for i in range(n) if bits>>i&1)


def compare(a,b,model,raw,order):
    require(a[MODEL]==b[MODEL]==model, 'model')
    require(a['Exif.MakerNote.ByteOrder']==b['Exif.MakerNote.ByteOrder'], 'MakerNote order')
    if model!='NIKON D750':
        require(a['Exif.MakerNote.ByteOrder']=={'<':'II','>':'MM'}[order], 'MakerNote endian')
    if model=='NIKON D750':
        require(a==b and 'Exif.NikonAf2.AFPointsUsed' in a and raw[:4]==b'0100', 'legacy')
        return 'legacy',''
    require(len(raw)==80 and raw[:4]==VERSION and raw[7] in (0,1), 'scope')
    require(octets(a[RAW])==raw and not any(k.startswith(TAG) for k in a), 'parent bytes')
    require(RAW not in b and TAG+'AFPointsUsed' not in b, 'unexpected CLI grouping')
    t = {k[len(TAG):]:v for k,v in b.items() if k.startswith(TAG)}
    require(octets(t['Version'])==VERSION, 'version')
    numbers = [int(t[key]) for key in GEOMETRY]
    span = octets(t['0x0008'])
    reconstructed = (VERSION+bytes([int(t['AFDetectionMethod']),int(t['AFAreaMode']),int(t['0x0006']),
                                   int(t['AFCoordinatesAvailable'])])+span+pack(order+'6H',*numbers)
                     +bytes([int(t['FocusResult'])])+octets(t['0x004b']))
    require(len(span)==54 and reconstructed==raw, 'full byte comparison')
    if not raw[7]:
        require(raw[5] in (197,207) and not any(numbers), 'unseen bitmap combination')
        return 'bitmap',points(b[MODEL],span)
    require(tuple(numbers)==unpack_from(order+'6H',raw,62), 'geometry')
    return 'direct',''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('parent',type=Path)
    p.add_argument('head',type=Path)
    args = p.parse_args()
    old,new = (q.resolve(strict=True) for q in (args.parent,args.head))
    cases = {}
    with tempfile.TemporaryDirectory(prefix='af0402-',dir=Path.cwd()) as directory:
        for inner,outer in product('<>',repeat=2):
            suffix = ('I' if inner=='<' else 'M') + ('I' if outer=='<' else 'M')
            for label,model,direct,result in (('23','NIKON Z5_2',0,1),('21','NIKON Z50_2',0,1),
                                             ('r0','NIKON Z50_2',1,0),('r1','NIKON Z50_2',1,1)):
                path = Path(directory)/(label+suffix+'.exv')
                payload = shot(model,direct,result,inner)
                path.write_bytes(exv(model,payload,inner,outer))
                cases[path] = model,payload,inner,label
        a,_ = read(old,list(cases))
        b,_ = read(new,list(cases))
        for path,(model,payload,inner,label) in cases.items():
            kind,text = compare(a[path.name],b[path.name],model,payload,inner)
            expected = {'23':'A23','21':'B2','r0':'','r1':''}[label]
            require(text==expected and kind==('bitmap' if expected else 'direct'), path.name)
            require(int(b[path.name][TAG+'FocusResult'])==payload[74], 'result')
            print(path.name,kind,text or 'result='+str(payload[74]),hashlib.sha256(payload).hexdigest())
        print('PASS 16/16, including 8 mixed TIFF byte orders')


if __name__=='__main__':
    main()
