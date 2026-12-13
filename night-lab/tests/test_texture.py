import csv,json,unittest,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from afnight.texture import (target,crop,gradients,energy,compare,offsets,
    correlate,challenges,rates,stratified,PLAN,patches,metadata,cv2)

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/'examples/texture'
SOURCE=ROOT.parent/'private/night/forest'
BUNDLE=SOURCE/PLAN['archive']['file']


class Test(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.g=np.random.default_rng(778).integers(0,180,(68,68),dtype=np.uint8)

    def test_center(self):
        self.assertEqual(target([(193,128),(191,128)]),(191,128))
        self.assertIsNone(target([]))
        self.assertEqual(target([(195.5,124.5)]),(196,124))
        with self.assertRaises(ValueError):crop(self.g,48,(11,0))

    def test_exact_sobel(self):
        x=self.g.astype(np.float32)
        padded=np.pad(x,1,'reflect')
        y=np.lib.stride_tricks.sliding_window_view(padded,(3,3))
        k=np.float32([[-1,0,1],[-2,0,2],[-1,0,1]])
        actual=np.sum(y*k,axis=(2,3))**2+np.sum(y*k.T,axis=(2,3))**2
        np.testing.assert_array_equal(actual,gradients(self.g))
        self.assertEqual(energy(gradients(self.g)),round(float(actual.mean()),2))
        self.assertEqual(compare(100,50),(1,1))
        self.assertEqual(compare(100,200),(1,0))
        self.assertEqual(compare(0,50),(None,None))

    def test_correlation(self):
        for xy in ((4,0),(0,4),(-4,0),(0,-4)):
            self.assertEqual(correlate(self.g,self.g,xy),(0,0))
        self.assertIsNone(correlate(np.zeros_like(self.g),self.g,(0,0)))

    def test_design(self):
        self.assertEqual(len(list(offsets(self.g))),3*4*4*2)
        actual=list(challenges(self.g,1))
        self.assertEqual(len(actual),4*4*7*3*2)
        self.assertTrue(all(a[3]==0 for a in actual if a[0]=='unchanged' and a[1]!='fixed'))

    def test_groups(self):
        x={('train','a','1'):[1]*4,('train','a','2'):[1]*4,('val','b','3'):[None]*4}
        r=rates(x)
        self.assertEqual((r['images'],r['events'],r['unknown'],r['percentage'],r['equal_group_percentage']),
                         (3,8,4,66.6667,50))
        self.assertEqual(stratified(x),[50.,50.])

    def test_pinned(self):
        for f,h in json.loads((EX/'checks.json').read_text())['sources'].items():
            p=EX/f if f.endswith('json') else ROOT/'afnight'/f
            self.assertEqual(hashlib.sha256(p.read_text('utf8').encode()).hexdigest(),h)
        with (EX/'per_image.csv').open(encoding='utf8') as f:
            r=[v for v in csv.DictReader(f) if v['outcome']=='either']
        self.assertEqual((len(r),sum(int(x['events']) for x in r)),(189,5))

    @unittest.skipUnless(BUNDLE.is_file(),'local photographed texture archive not supplied')
    def test_primary_real(self):
        counts=Counter()
        data=defaultdict(list)
        for k,g,s,gray in patches(metadata(SOURCE),BUNDLE,counts):
            for a,b in ((4,0),(-4,0),(0,4),(0,-4)):
                patch0=gray[22:46,22:46]
                patch1=gray[22+b:46+b,22+a:46+a]
                ratio=energy(gradients(patch1))/energy(gradients(patch0))
                data[s,g,k].append(int(ratio<=.5 or ratio>=2))
        self.assertEqual(sum(v for (s,a),v in counts.items() if a=='verified'),500)
        self.assertEqual((rates(data)['groups'],rates(data)['events']),(41,5))

if __name__=='__main__':unittest.main()
