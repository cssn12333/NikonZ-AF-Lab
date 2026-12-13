"""Pair the 16-case review's Exiv2 builds on the AF Lab v0.2.0 corpus.

Requires night-lab from that release and Pillow for blank JPEGs. No downloads.
The optional rewrite check modifies only newly generated temporary JPEGs.
"""
import argparse, csv, hashlib, json, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path
from review import TAG, GEOMETRY, require, read, compare
from autofocus import parse


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def reference(folder,name):
    with (folder/(name+'.csv')).open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    lookup = {row['name']:row for row in rows}
    require(len(lookup)==len(rows), 'duplicate reference')
    return lookup


def verify(af, pair, cases, ref, real):
    records = []
    paths = [path for path,_,_ in cases]
    require({p.name for p in paths} == set(ref), 'reference coverage')
    (a,wa),(b,wb) = (read(exe,paths,allow_xmp=real) for exe in pair)
    counts = Counter()
    for p,model,expected in cases:
        name = p.name
        body = 'NIKON '+model
        data = af.original_block(p)
        require(expected is None or expected==data, 'generation mismatch')
        branch,labels = compare(a[name],b[name],body,data,'<')
        row = ref[name]
        require(row['model']==model and row['layout']==data[:4].decode(), name)
        require(row['branch']==('control' if branch=='legacy' else branch), name)
        num = 0
        if branch != 'legacy':
            v = parse(a[name])
            require(v==parse(b[name]), 'downstream reader disagrees')
            require(v['resultCode']==int(row['FocusResult']) and
                    v['detectionCode']==int(row['AFDetectionMethod']) and
                    v['areaModeCode']==int(row['AFAreaMode']) and
                    v['coordinatesAvailable']==int(row['AFCoordinatesAvailable']), name)
            if branch=='bitmap':
                require('center' not in v and ','.join(v['inferredPointLabels'])==labels, name)
            else:
                require('inferredPointLabels' not in v and
                        v['canvas']+v['center']+v['size']==[int(row[k]) for k in GEOMETRY], name)
            require(row['AFPointsUsed']==labels, name)
            for k in af.EXTRA+GEOMETRY:
                value = b[name][TAG+k]
                if branch=='bitmap' and k in GEOMETRY:
                    require(value=='0' and not row[k], (name,k))
                else:
                    require(value==row[k], (name,k,value,row[k]))
                    num += 1
            counts['compared_nonempty_numeric'] += num
            counts['reconstructed_bytes'] += 80
            if labels:
                counts['point_names'] += len(labels.split(','))
        counts[model+'_'+branch] += 1
        records.append([name,model,branch,num,len(labels.split(',')) if labels else 0])
    counts.update(parent_xmp_warnings=wa, head_xmp_warnings=wb)
    return dict(sorted(counts.items())), records


def rewrite(af,exe,folder,cases):
    # Cases come exclusively from af.toy_cases(), never from the optional manifest.
    text = 'X'*512
    subset = [(path,block) for path,body,block in cases if body!='D750']
    require(len(subset)==544 and all(p.parent==folder and p.is_file() and not p.is_symlink()
        and p.stat().st_nlink==1 and p.suffix=='.jpg' and b[:4]==b'0402' for p,b in subset), 'scope')
    for i in range(0,len(subset),20):
        paths = [f for f,_ in subset[i:i+20]]
        proc = subprocess.run([str(exe),'-Mset Exif.Image.Artist '+text,*paths],capture_output=True,timeout=60)
        require(not proc.returncode and not proc.stderr, 'write failed')
        for path,block in subset[i:i+20]:
            require(af.original_block(path)==block and text.encode() in path.read_bytes(), path.name)
    return len(subset)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for s in ['parent','head','lab','output']:
        p.add_argument(s,type=Path)
    p.add_argument('--inputs',type=Path,nargs='+')
    p.add_argument('--rewrite-synthetic',action='store_true')
    args = p.parse_args()
    pair = [x.resolve(strict=True) for x in (args.parent,args.head)]
    lab = args.lab.resolve(strict=True)
    sys.path.insert(0,str(lab))
    from afnight import afcompat as af
    source = lab/'examples'/'afcompat'
    args.output.mkdir(parents=True,exist_ok=False)
    stats = dict(parent_sha256=digest(pair[0]), head_sha256=digest(pair[1]))
    with tempfile.TemporaryDirectory(dir=args.output.resolve(),prefix='generated-') as folder:
        root = Path(folder)
        cases = []
        for name,model,b in af.toy_cases():
            require(Path(name).name==name and name.endswith('.jpg'), 'fixture name')
            af.jpeg(root/name,model,b)
            cases.append((root/name,model,b))
        require(len(cases)==545, 'expected AF Lab v0.2.0')
        stats['synthetic'],records = verify(af,pair,cases,reference(source,'synthetic'),False)
        if args.rewrite_synthetic:
            stats['preserved_0402_after_artist'] = rewrite(af,pair[1],root,cases)
    if args.inputs:
        dirs = [d.resolve(strict=True) for d in args.inputs]
        cases = af.private_inputs(source/'sources.csv',dirs)
        require(len(cases)==27,'manifest length')
        stats['files'],more = verify(af,pair,cases,reference(source,'real'),True)
        records.extend(more)
        require(cases==af.private_inputs(source/'sources.csv',dirs),'file changed')
    with (args.output/'audit.csv').open('x',encoding='utf8',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['name','body','branch','nonblank_numeric_reference_matches','point_labels_matched'])
        w.writerows(records)
    text = json.dumps(stats,indent=2,sort_keys=True)+'\n'
    (args.output/'summary.json').write_text(text,encoding='utf-8',newline='\n')
    print(text)


if __name__=='__main__':
    main()
