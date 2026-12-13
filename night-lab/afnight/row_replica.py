"""Verify identical values from two RAW decoders and a separate fixed phase test."""
from __future__ import annotations
import argparse, csv, hashlib, json, os, re, subprocess
from pathlib import Path
import numpy as np
from .rows import PLAN, HERE, decode, sources, measure, digest

FOLLOW=json.loads((HERE/'replication.json').read_text('utf8'))


def parse_pgm(data):
    header,sep,body=data.partition(b'\n')
    m=re.fullmatch(rb'P5 (\d+) (\d+) 65535',header)
    if not sep or not m:raise ValueError('Expected dnglab PGM 16-bit stream')
    w,h=map(int,m.groups())
    if w<1 or h<1 or len(body)!=2*w*h:raise ValueError('Size mismatch')
    return np.frombuffer(body,dtype='>u2').reshape(h,w).astype('<u2')


def matrix_sha(m):
    return hashlib.sha256(m.astype('<u2',copy=False).tobytes(order='C')).hexdigest()


def compare(m,other):
    same_size=m.shape==other.shape
    mismatch=int(np.count_nonzero(m!=other)) if same_size else None
    return dict(rawpy_size='x'.join(map(str,m.shape[::-1])),
                dnglab_size='x'.join(map(str,other.shape[::-1])),
                rawpy_sha256=matrix_sha(m),dnglab_sha256=matrix_sha(other),
                pixels=m.size,mismatched=mismatch,exact=same_size and mismatch==0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',nargs='+',required=True,type=Path)
    p.add_argument('--dnglab',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--include-reviews',action='store_true')
    a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    version=subprocess.run([a.dnglab,'--version'],capture_output=True,check=True,timeout=15)
    if '0.8.0' not in version.stdout.decode('utf8'):raise ValueError('Expected dnglab 0.8.0')
    cases=[(str(n)+'.NEF',v['sha'],n) for n,v in sources().items()]
    extra=FOLLOW['codes']
    if a.include_reviews:
        with (HERE/'checked.csv').open('r',encoding='utf8',newline='') as f:
            for r in csv.DictReader(f):
                k=extra.index(Path(r['file']).stem)
                cases.append((r['file'],r['sha256'],90001+k))
    compared=[]
    tests=[]
    tab=[]
    for name,sha,idx in cases:
        matches=[d/name for d in a.inputs if (d/name).is_file()]
        if len(matches)!=1:raise ValueError('Need one file for '+name)
        path=matches[0]
        m,b,w=decode(path,sha)
        probe=subprocess.run([a.dnglab,'analyze','--raw-pixel',path],capture_output=True,timeout=150,
                              env={**os.environ,'RAYON_NUM_THREADS':'1'})
        if probe.returncode:
            compared.append(dict(file=name,rawpy_size='x'.join(map(str,m.shape[::-1])),
                               dnglab_size='',rawpy_sha256=matrix_sha(m),dnglab_sha256='',pixels=m.size,
                               mismatched=None,exact=False))
        else:
            other=parse_pgm(probe.stdout)
            compared.append(dict(file=name,**compare(m,other)))
        print(name,compared[-1]['exact'],compared[-1]['mismatched'],flush=True)
        if idx>=90001:
            frame,observations,bands,report,anchor=measure(m,b,w,idx,dict(
                model='Z5II',size=[6064,4040],offset=0),9)
            report['passed']=bool(report['retained']>=100 and report['strict_minimum'] and
                           report['reduction_pct']>=10 and report['negative_pct']>60 and report['tail']<=.01)
            report['stage']='extra'
            tests.append(dict(file=name,**report))
            tab.extend(dict(file=name,**row) for row in observations)
    rows=[('decoders',compared),('holdout',tests),('holdout_phases',tab)]
    a.out.mkdir(parents=True)
    for stem,items in rows:
        if not items:continue
        with (a.out/(stem+'.csv')).open('w',encoding='utf8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(items[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(items)
    summary=dict(checked=len(cases),exact=sum(r['exact'] for r in compared),
                 pixels=sum(r['pixels'] for r in compared),extra_passed=sum(r['passed'] for r in tests),
                 extra_required=len(extra),plan_sha256=digest(HERE/'replication.json'),
                 code_sha256=digest(Path(__file__)),base_sha256=digest(Path(__file__).with_name('rows.py')))
    (a.out/'agreement.json').write_text(json.dumps(summary,indent=2)+'\n','utf8',newline='\n')
    print(summary)


if __name__=='__main__':main()
