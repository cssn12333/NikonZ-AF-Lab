from pathlib import Path
import math, unittest, tempfile, json, csv, itertools, random
from afnight.forest import (point, matches, guidance, bounds, unique, frame, analyze,
                            selection, detection, metadata, group_average)

EX=Path(__file__).resolve().parents[1]/'examples/forest'
DATA=EX.parents[2]/'private/night/forest'


def make(eyes,pred,group='g',present=True):
    return frame(dict(items=[dict(kind='eye',point_xy=p) for p in eyes],
        candidates=[dict(kind='eye',box_xyxy=[x-1,y-1,x+1,y+1],score=.70) for x,y in pred],
        cohort='hard',origin='hard',key='x',group=group,
        presence='present' if present else 'absent'))


class Test(unittest.TestCase):
    def test_equal_and_not_equal(self):
        box={'kind':'eye','box_xyxy':[1.25,2.5,4.75,5.5],'score':.9}
        self.assertEqual(point(box),(3,4))
        pred=dict(key='x',items=[box],candidates=[box],group='g',origin='hard',cohort='hard',presence='present')
        a,b=frame(pred),make([(3,4)],[(3,4)])
        self.assertEqual((a['n'],b['n'],a['rect'],b['rect']),(0,0,True,False))
        self.assertEqual((guidance([a,b])['same_rect'],guidance([a,b])['same_center']),(1,2))

    def test_selection(self):
        a,b,c=[dict(kind=k,score=s) for k,s in (('head',1),('eye',.5999),('eye',.60))]
        self.assertIs(selection([a,b,c]),c)
        self.assertIs(selection([a,b]),a)
        self.assertIs(selection([c,dict(c)]),c)
        self.assertIsNone(selection([b]))

    def test_unassessed_versus_empty(self):
        p=make([],[(0,0)])
        e=make([],[(0,0)],present=False)
        v=guidance([p,e])
        self.assertEqual((v['selected_eyes'],v['eye_selected_unassessed'],v['selected_eye_on_absent']),(2,1,1))
        self.assertEqual(detection([p,e],4)['fp'],1)
        self.assertEqual(detection([p,e],4)['ignored_predictions'],1)
        self.assertEqual(bounds([p,e],0)['selection_precision_upper_pct'],50)

    def test_maximum_matching(self):
        self.assertEqual(matches([(2,0),(0,0)],[(0,0),(5,0)],3),2)
        self.assertEqual(matches([(2,0),(2,0)],[(0,0)],2),1)
        rng=random.Random(409)
        for _ in range(100):
            a,b=([tuple(rng.choices(range(7),k=2)) for _ in range(4)] for _ in range(2))
            expected=max(sum(math.dist(x,y)<=2 for x,y in zip(a,order)) for order in itertools.permutations(b))
            self.assertEqual(matches(a,b,2),expected)
            self.assertEqual(matches(b,a,2),expected)

    def test_reference_disks(self):
        a=[make([(0,0)],[(d,0)]) for d in (0,2,4,6,8)]
        self.assertEqual(guidance(a)['labelled_eye_hit_4px'],3)
        self.assertEqual([bounds(a,2)[k] for k in ('hits_lower','hits_upper','uncertain')],[2,4,2])
        self.assertEqual(group_average([*a,make([(0,0)],[],group='f')],4),(2,30.))
        with self.assertRaises(ValueError):bounds([],5)

    def test_duplicate(self):
        with self.assertRaises(ValueError):unique([dict(image_id='i')]*2)
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'benchmark/v1/lock.json'
            f.parent.mkdir(parents=True)
            f.write_bytes(b'{}')
            with self.assertRaises(ValueError):metadata(Path(d))

    def test_reference_tables(self):
        with (EX/'guidance.csv').open(encoding='utf8') as f:tab={r['scope']:r for r in csv.DictReader(f)}
        v=tab['pooled']
        for k in ('same_rect','selected_eyes','labelled_eye_frames','supported','labelled_eye_hit_4px'):
            self.assertEqual(int(v[k]),int(tab['ordinary'][k])+int(tab['hard'][k]))
        self.assertEqual((int(v['same_rect']),int(v['labelled_eye_hit_4px'])),(350,379))

    @unittest.skipUnless((DATA/'benchmark/v1/lock.json').is_file(),'full local metadata not supplied')
    def test_real(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'review'
            report=analyze(DATA,out)
            self.assertEqual(report['frame_count'],1000)
            self.assertEqual(sum(report['verified_integer_fields'].values()),46)
            for p in out.iterdir():self.assertEqual(p.read_bytes(),(EX/p.name).read_bytes())

if __name__=='__main__':unittest.main()
