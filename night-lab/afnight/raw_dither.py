"""Compare two unscaled 14-bit Nikon mosaics at identical coordinates.

For this sample set only. All image reads are local, no modification or network.
The predicted one-code difference is an algebraic consequence of the identity
table case of rawler v0.8.0. See the linked project note for prior work by Fornax.
"""
from __future__ import annotations
import argparse, hashlib, os, struct, subprocess
from pathlib import Path
import numpy as np

BASE=1<<16
A=15700
MOD=A*BASE-1
CHUNK=32768


def tiff(blob):
    endian={b'II*\x00':'<',b'MM\x00*':'>'}.get(blob[:4])
    if endian is None:raise ValueError('TIFF order')
    def unpack(pos,format):
        return struct.unpack_from(endian+format,blob,pos)
    def read(pos,k,raw=False):
        if pos<8 or pos+2>len(blob):raise ValueError('Directory address')
        n,=unpack(pos,'H')
        if pos+6+n*12>len(blob):raise ValueError('Truncated directory')
        matches=[]
        for i in range(n):
            off=pos+2+i*12
            key,fmt,count,address=unpack(off,'HHII')
            if k!=key:continue
            if fmt not in (1,3,4,7) or count<=0:raise ValueError('Field type')
            width={1:1,3:2,4:4,7:1}[fmt]
            start=off+8 if count*width<=4 else address
            if start+count*width>len(blob):raise ValueError('Incomplete value')
            if raw:
                matches.append(blob[start:start+count*width])
            else:
                if count>128:raise ValueError('Unexpected count')
                matches.append(unpack(start,str(count)+{1:'B',3:'H',4:'I',7:'B'}[fmt]))
        if len(matches)!=1:raise ValueError('Missing or duplicate field '+hex(k))
        return matches[0]
    return unpack(4,'I')[0],read


def identity_header(blob):
    first,value=tiff(blob)
    exif,=value(first,0x8769)
    maker=value(exif,0x927c,True)
    if not maker.startswith(b'Nikon\x00\x02'):raise ValueError('Nikon header')
    local,pick=tiff(maker[10:])
    info=pick(local,0x96,True)
    if info[:2]!=b'F0':raise ValueError('Require 0x4630 identity path, found '+info[:2].hex())
    candidates=[]
    for addr in value(first,0x14a):
        if value(addr,0x103)!=(34713,):continue
        where,=value(addr,0x111)
        size,=value(addr,0x117)
        if size==0 and where==0:continue
        # Other SubIFDs can store additional 12-bit auxiliary planes (e.g. Z6).
        if value(addr,0x102)!=(14,):continue
        if where<=0 or size<3 or where+size>len(blob):
            raise ValueError('Unexpected strip')
        candidates.append(int.from_bytes(blob[where:where+3],'big'))
    if len(candidates)!=1:raise ValueError('Expected one compressed strip')
    return candidates[0]


def states(initial,n):
    """MWC states in raster order, computed in blocks using modular exponentiation."""
    if not 0<=initial<2**24 or n<0:raise ValueError('Bad initial state or length')
    if n==0:return
    powers=np.fromiter((pow(A,i,MOD) for i in range(min(n,CHUNK))),dtype=np.int64)
    jump=pow(A,CHUNK,MOD)
    for i in range(0,n,CHUNK):
        yield powers[:min(n-i,CHUNK)]*initial%MOD
        initial=initial*jump%MOD


def prediction(a,initial):
    if a.ndim!=2 or a.dtype!=np.uint16 or int(a.max())>=16384:
        raise ValueError('14-bit array only')
    src=a.ravel()
    other=src.copy()
    for j,x in enumerate(states(initial,src.size)):
        block=other[j*CHUNK:j*CHUNK+len(x)]
        block-=(block>0)&(block<16383)&((x%2048)<1536)
    return other.reshape(a.shape)


def decode(path,exe):
    import rawpy
    with rawpy.imread(str(path)) as frame:
        a=frame.raw_image.copy()
    proc=subprocess.run([exe,'analyze','--raw-pixel',path],capture_output=True,
                        env={**os.environ,'RAYON_NUM_THREADS':'1'},timeout=120,check=True)
    header,sep,body=proc.stdout.partition(b'\n')
    if not sep or header!=f'P5 {a.shape[1]} {a.shape[0]} 65535'.encode():
        raise ValueError('Unexpected PGM format')
    b=np.frombuffer(body,dtype='>u2').reshape(a.shape).astype(np.uint16)
    return a,b


def stats(a,b,seed):
    if a.shape!=b.shape:raise ValueError('Pixel grids differ')
    delta=a.astype(np.int32)-b
    equal=int(np.count_nonzero(delta==0))
    lower=int(np.count_nonzero(delta==1))
    fitted=prediction(a,seed)
    wrong=prediction(a,seed^1)
    return dict(pixels=a.size,equal=equal,one_lower=lower,other=a.size-equal-lower,
                minimum=int(delta.min()),maximum=int(delta.max()),
                remaining=int(np.count_nonzero(fitted!=b)),
                wrong_seed_errors=int(np.count_nonzero(wrong!=b)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--dnglab',type=Path,required=True)
    p.add_argument('--expected-sha256',required=True)
    a=p.parse_args()
    blob=a.input.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=a.expected_sha256.lower():
        p.error('Input SHA-256 mismatch')
    seed=identity_header(blob)
    one,two=decode(a.input,a.dnglab.resolve())
    print(stats(one,two,seed))


if __name__=='__main__':main()
