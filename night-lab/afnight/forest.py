"""Offline audit of the frozen forest-bird-af 1000 detector annotations.

No images, network model, training or camera code. Only --fetch accesses the
network and it is restricted to the hash-verified upstream metadata manifest.
"""
from __future__ import annotations
import argparse, csv, json, math, re, hashlib, urllib.request
from statistics import mean
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]/'examples/forest'
SHA='e448bc11ad3d65b71c721482e33cc94fafb5ab5b'
URL='https://raw.githubusercontent.com/aoyukkk/forest-bird-af/'+SHA+'/'
PLAN=json.loads((BASE/'protocol.json').read_text('utf8'))
LIMITS=PLAN['thresholds']
PARTS=('eye','head','bird')
SLOT={0:'bird',1:'head',2:'eye',3:'eye',4:'bird'}
BODY='e8d371e77efc3035d0c633c8c90aa4851f1675e5abcf7999edb23adc6439722b'
R=PLAN['primary_radius']


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def digest(raw):return hashlib.sha256(raw).hexdigest()


def metadata(base,fetch=False):
    source=json.loads((BASE/'sources.json').read_text('utf8'))
    if source["commit"]!=SHA or len(source['files'])!=20:raise ValueError('Unexpected source')
    cache={}
    for f in source['files']:
        name=f['path']
        if (not re.fullmatch(r'(benchmark|data|experiments)/[A-Za-z0-9/-]+\.jsonl?',name)
                or name in cache or not 0<f['bytes']<1000000):
            raise ValueError(name)
        path=base/name
        if not path.resolve().is_relative_to(base.resolve()):raise ValueError('Invalid directory')
        if path.exists():raw=path.read_bytes()
        elif fetch:
            with urllib.request.build_opener(Direct).open(URL+name,timeout=30) as res:
                raw=res.read(f['bytes']+1)
        else:raise FileNotFoundError(path)
        if digest(raw)!=f['sha256'] or len(raw)!=f['bytes']:raise ValueError('Source changed '+name)
        if not path.exists():
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as stream:stream.write(raw)
        cache[name]=raw
    return cache


def unique(seq):
    result={}
    for row in seq:
        key=row['image_id']
        if key in result:raise ValueError('Duplicate '+key)
        result[key]=row
    return result


def selected_dataset(data):
    def read(f):return json.loads(data[f])
    def rows(f):return [json.loads(s) for s in data[f].splitlines() if s.strip()]
    def idx(f):return unique(rows(f))
    old=read('benchmark/v1/lock.json')
    new=read('benchmark/1000/lock.json')
    cohort='benchmark/500/cohort.json'
    if (digest(data[cohort])!=new['hard_cohort_sha256']
            or not old['firmware_body_sha256']==BODY==new['firmware_body_sha256']
            or any(read(n)['model_body_sha256']!=BODY for n in old['native_runtime_locks'])):
        raise ValueError('Body or cohort mismatch')
    for prefix,entries in [('',old['source_sha256']),('benchmark/1000/',new['sha256'])]:
        for f,expected in entries.items():
            if digest(data[prefix+f].replace(b'\r\n',b'\n'))!=expected:raise ValueError(f)
    split=unique(read(old['split_manifest'])['images'])
    refs=idx(old['labels'])
    first=idx(old['first_pass'])
    preds=unique(row for f in old['native_predictions'] for row in rows(f))
    output=[]
    hard=read(cohort)['image_ids']
    for key in hard:
        label,pred,s,rev=refs[key],preds[key],split[key],first[key]
        ann=label['annotation_image']
        if (not ann['input_chw_u8_sha256']==s['input_sha256']==pred['input_sha256']
                or not ann['preprocess_id']==s['preprocess_id']==pred['preprocess_id']
                or not (ann['width']==384 and ann['height']==256 and label['in_queue'])
                or ann['png_sha256']!=s['png_sha256'] or label['split']!=s['split']
                or not rev['confirmed'] or rev['review_status']!='confirmed'
                or any(rev[k]!=label[k] for k in ('presence','items','annotation_image','revision'))):
            raise ValueError('Hard mismatch '+key)
        c=[dict(kind=SLOT[o['class_slot']],box_xyxy=o['box_input_xyxy'],score=o['native_integer_score']/1000)
           for o in pred['candidates'] if o['class_slot'] in SLOT]
        output.append(dict(key=key,sha=s['input_sha256'],cohort='hard',origin='hard',
                           group=s['leakage_group_id'],presence=label['presence'],items=label['items'],candidates=c))
    manifest,labels,stock=[idx('benchmark/1000/ordinary-'+f+'.jsonl') for f in ('manifest','labels','firmware')]
    if not (len(hard)==len(labels)==500 and labels.keys()==manifest.keys()==stock.keys()):
        raise ValueError('Wrong cohort size')
    for key,m in sorted(manifest.items()):
        label,pred=labels[key],stock[key]
        if (not m['input_sha256']==pred['input_sha256']==label['input_sha256'] or label['presence']!='present'):
            raise ValueError('Ordinary mismatch '+key)
        output.append(dict(key=key,sha=m['input_sha256'],cohort='ordinary',origin=m['source'],
                           group=None,presence='present',items=label['items'],candidates=pred['candidates']))
    if len({v['key'] for v in output})!=1000 or len({v['sha'] for v in output})!=1000:
        raise ValueError('Overlapping identifiers or duplicate inputs')
    return output


def point(item):
    if 'point_xy' in item:return tuple(item['point_xy'])
    left,top,right,bottom=item['box_xyxy']
    return ((left+right)/2,(top+bottom)/2)


def inside(p,item):
    a,b,c,d=item['box_xyxy']
    return a<=p[0]<=c and b<=p[1]<=d


def selection(candidates):
    """First high-priority type. Ties use publication order."""
    for kind in PARTS:
        ok=[t for t in candidates if t['kind']==kind and t['score']>=LIMITS[kind]]
        if ok:return max(ok,key=lambda x:x['score'])
    return None


def matches(points,targets,radius):
    """Exact cardinality, via subsets of still available targets for small crowds."""
    if radius<0:return 0
    if len(points)<len(targets):points,targets=targets,points
    if len(targets)>15:raise ValueError('Beyond this audit protocol')
    links=[[1<<j for j,t in enumerate(targets) if math.dist(p,t)<=radius] for p in points]
    @lru_cache(maxsize=None)
    def solve(i,free):
        if not free or i==len(points):return 0
        answer=solve(i+1,free)
        for j in links[i]:
            if free&j:answer=max(answer,1+solve(i+1,free^j))
        return answer
    return solve(0,(1<<len(targets))-1)


def frame(v):
    eyes=[a for a in v['items'] if a['kind']=='eye']
    gt=[point(a) for a in eyes]
    pred=[point(a) for a in v['candidates'] if a['kind']=='eye']
    choice=selection(v['candidates'])
    actual=choice['kind'] if choice else 'none'
    present=v['presence']=='present'
    xy=point(choice) if choice else None
    dist=min((math.dist(xy,g) for g in gt),default=math.inf) if xy else math.inf
    support=present and xy is not None and (dist<=R or any(
        inside(xy,i) for i in v['items'] if i['kind'] in ('head','bird')))
    rect=actual=='eye' and any(eye.get('box_xyxy')==choice['box_xyxy'] for eye in eyes)
    nearest=dist if actual=='eye' else math.inf
    return dict(key=v['key'],origin=v['origin'],cohort=v['cohort'],group=v['group'],
                present=present,support=support,kind=actual,n=nearest,rect=rect,gt=gt,pred=pred)

def divide(num,den):return None if not den else round(100*num/den,5)


def guidance(values):
    tracked=[v for v in values if v['kind']=='eye']
    labelled=[v for v in values if v['gt']]
    evaluated=[v for v in tracked if v['gt']]
    confirmed=sum(v['n']<=R for v in evaluated)
    d=dict(total=len(values),present=sum(v['present'] for v in values),
           supported=sum(v['support'] for v in values),
           explicit_empty=sum(not v['present'] for v in values),
           empty_selected=sum(not v['present'] and v['kind']!='none' for v in values),
           abstain_present=sum(v['present'] and v['kind']=='none' for v in values),
           outside_labelled_geometry=sum(v['present'] and v['kind']!='none' and not v['support'] for v in values),
           labelled_eye_frames=len(labelled),labelled_eye_hit_4px=confirmed,
           labelled_eye_hit_8px=sum(v['n']<=8 for v in evaluated),
           labelled_eye_selected_miss_4px=len(evaluated)-confirmed,
           eye_selected_unassessed=sum(not v['gt'] and v['present'] for v in tracked),
           selected_eye_on_absent=sum(not v['present'] for v in tracked),
           selected_eyes=len(tracked),selected_head=sum(v['kind']=='head' for v in values),
           selected_body=sum(v['kind']=='bird' for v in values),
           labelled_eye_not_selected=len(labelled)-len(evaluated),
           same_center=sum(v['n']==0 for v in evaluated),
           same_rect=sum(v['rect'] for v in evaluated))
    if d['selected_eyes']!=len(evaluated)+d['selected_eye_on_absent']+d['eye_selected_unassessed']:
        raise ValueError('Unreconciled eye selection')
    if d['abstain_present']+d['outside_labelled_geometry']+d['supported']!=d['present']:
        raise ValueError('Unreconciled support')
    d.update(subset_of_support_pct=divide(confirmed,d['supported']),
             known_precision_pct=divide(confirmed,len(evaluated)+d['selected_eye_on_absent']),
             labelled_frame_hit_pct=divide(confirmed,len(labelled)))
    for k in PARTS:
        d['supported_via_'+k]=sum(v['kind']==k and v['support'] for v in values)
    return d


def detection(group,radius):
    eligible=[r for r in group if r['gt'] or not r['present']]
    ignored=sum(len(r['pred']) for r in group if not r['gt'] and r['present'])
    npred=sum(len(r['pred']) for r in eligible)
    nref=sum(len(r['gt']) for r in eligible)
    tp=sum(matches(r['pred'],r['gt'],radius) for r in eligible)
    return dict(tp=tp,fp=npred-tp,fn=nref-tp,labelled_images=sum(bool(r['gt']) for r in group),
                evaluated_images=len(eligible),ignored_predictions=ignored,f1_pct=divide(2*tp,nref+npred))


def group_average(values,radius):
    groups=defaultdict(list)
    for v in values:
        if v['gt'] and v['group'] is not None:groups[v['group']].append(int(v['n']<=radius))
    return len(groups),round(100*mean(mean(a) for a in groups.values()),5) if groups else None


def bounds(values,epsilon):
    """Independent disks in the input plane. Detection bounds need not both be sharp."""
    if not 0<=epsilon<=R:raise ValueError(epsilon)
    a=guidance(values)
    low=sum(v['n']<=R-epsilon for v in values)
    high=sum(v['n']<=R+epsilon for v in values)
    k,glo=group_average(values,R-epsilon)
    _,ghi=group_average(values,R+epsilon)
    t=detection(values,R-epsilon)
    u=detection(values,R+epsilon)
    return dict(epsilon=epsilon,labelled=a['labelled_eye_frames'],selected=a['selected_eyes'],
                hits_lower=low,hits_upper=high,uncertain=high-low,
                labelled_rate_lower_pct=divide(low,a['labelled_eye_frames']),
                labelled_rate_upper_pct=divide(high,a['labelled_eye_frames']),
                selection_precision_lower_pct=divide(low,a['selected_eyes']),
                selection_precision_upper_pct=divide(high+a['eye_selected_unassessed'],a['selected_eyes']),
                hard_groups=k or None,group_lower_pct=glo,group_upper_pct=ghi,
                all_candidate_tp_lower=t['tp'],all_candidate_tp_upper=u['tp'],
                all_candidate_f1_lower_pct=t['f1_pct'],all_candidate_f1_upper_pct=u['f1_pct'])


def check(cohort,values,official):
    g=guidance(values)
    tested={}
    for k,v in official['guidance'].items():
        if k in g:tested[k]=(g[k],v)
    if len(tested)<10:raise ValueError('Insufficient reference fields')
    for r,stem in ((4,'eye'),(8,'eye_8px')):
        counts=detection(values,r)
        for k in ('tp','fp','fn','labelled_images','evaluated_images','ignored_predictions'):
            tested[stem+'.'+k]=(counts[k],official['detection'][stem][k])
    failures={k:v for k,v in tested.items() if v[0]!=v[1]}
    if failures:raise ValueError((cohort,failures))
    return len(tested)


def analyze(source,output,fetch=False):
    data=metadata(source,fetch)
    items=[frame(f) for f in selected_dataset(data)]
    ref=json.loads(data['benchmark/1000/firmware-composite-af-v3.json'])['firmware']['cohorts']
    tables=defaultdict(list)
    verified={}
    for name in ('hard','ordinary','local-photo','NABirds','pooled'):
        values=[r for r in items if name in (r['origin'],r['cohort'],'pooled')]
        if name in ref:verified[name]=check(name,values,ref[name])
        g=guidance(values)
        tables['guidance'].append(dict(scope=name,**g))
        eligible=sum(bool(v['gt']) for v in values)
        for r in PLAN['radii']:
            n=sum(v['n']<=r for v in values)
            k,gr=group_average(values,r) if name=='hard' else (0,None)
            tables['radii'].append(dict(scope=name,radius=r,selected_hits=n,
                  labelled_hit_pct=divide(n,eligible),hard_groups=k or None,group_pct=gr,**detection(values,r)))
        for e in PLAN['uncertainty']:
            b=bounds(values,e)
            if name!='hard':b.update(hard_groups=None,group_lower_pct=None,group_upper_pct=None)
            tables['uncertainty'].append(dict(scope=name,**b))
        for kind in ('eye','head','bird','none'):
            selected=[v for v in values if v['kind']==kind]
            tables['path'].append(dict(scope=name,kind=kind,count=len(selected),
                 supported=sum(x['support'] for x in selected),no_eye_label_present=sum(
                     x['present'] and not x['gt'] for x in selected),
                 has_eye_label=sum(bool(x['gt']) for x in selected),
                 hit_selected_eye=sum(x['n']<=R for x in selected)))
    if set(verified)!={'ordinary','hard'}:raise ValueError("Incomplete verification")
    output.mkdir(exist_ok=False,parents=True)
    for name,rows in tables.items():
        with (output/(name+'.csv')).open('w',encoding='utf8',newline='') as fp:
            w=csv.DictWriter(fp,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    report=dict(scope='retrospective geometry only',commit=SHA,source_images_read=0,
                verified_integer_fields=verified,hashes_verified=len(data),
                frame_count=len(items),hard_groups=len({v['group'] for v in items if v['cohort']=='hard'}))
    (output/'check.json').write_text(json.dumps(report,indent=2)+'\n','utf8',newline='\n')
    return report


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--data',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--fetch',action='store_true')
    args=a.parse_args()
    print(analyze(args.data,args.out,args.fetch))


if __name__=='__main__':main()
