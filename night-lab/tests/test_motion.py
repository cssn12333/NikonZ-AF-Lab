import csv,json,unittest
from pathlib import Path
import numpy as np
from afnight.motion import block, convolve, dep, nssd, compare_shapes, records, tests
from afnight.motion_register import cost, cross
from afnight.spacing import grid_kernel,schedule,jobs,hashes

BASE=Path(__file__).resolve().parents[1]
DATA=BASE.parent/'private/night/motion/original.rar'
FOLDER=BASE/'examples/motion'


class MotionTest(unittest.TestCase):
    def test_area_reductions(self):
        y,x=np.indices((255,255))
        inp=x+3*y
        self.assertEqual(block(inp,2).shape,(127,127))
        self.assertAlmostEqual(block(inp,2)[0,0],2)
        self.assertAlmostEqual(block(inp,3)[-1,-1],254*4-4)

    def test_convolution_convention(self):
        mat=np.zeros((96,96),float)
        mat[42,45]=1
        kernel=np.zeros((5,5))
        kernel[2,4]=1
        got=convolve(mat,kernel)
        self.assertAlmostEqual(got[42,47],1)
        self.assertAlmostEqual(float(got.sum()),1)

    def test_surface(self):
        rng=np.random.default_rng(203)
        x=rng.uniform(0,1,(128,128))
        y=np.roll(x,(3,-4),axis=(0,1))
        z=cost(x,y)
        self.assertEqual(z.shape,(29,29))
        self.assertEqual(np.unravel_index(int(z.argmin()),z.shape),(11,18))
        for dx,dy in ((1,2),(-14,-14),(14,14),(-5,9)):
            s=np.roll(x,(-dy,-dx),axis=(0,1))
            self.assertAlmostEqual(z[14+dy,14+dx],nssd(s,y),11)

    def test_no_held_target_use(self):
        a=np.ones((29,29))
        b=np.ones_like(a)*7
        a[12,14]=0
        b[26,20]=0
        check=cross([a,a,a,b])
        self.assertEqual(check[-1],(0,7,0,0,-2))
        self.assertFalse(any(tests(dict(n=20,round=4,line=10,unknown=6)).values()))

    def test_recorded_rows(self):
        with (FOLDER/'outcomes.csv').open(encoding='utf8') as h:
            cases=list(csv.DictReader(h))
        primary=[v for v in cases if v['arm']=='measured' and v['stride']=='1']
        self.assertEqual((len(primary),sum(r['shape']=='round' for r in primary)),(288,114))
        self.assertEqual({r['shape'] for r in cases if r['arm']=='identity'},{'none'})
        with (FOLDER/'registration.csv').open(encoding='utf8') as h:rows=list(csv.DictReader(h))
        self.assertEqual(sum(r['exposure']==r['winner_held'] for r in rows if r['orientation']=='reflected'),32)
        self.assertEqual(sum(r['exposure']==r['winner_held'] for r in rows if r['orientation']=='convolution'),20)

    def test_rms_measurement(self):
        f=np.zeros((5,5),dtype=float)
        f[2,1],f[2,3]=.2,.8
        for target in (0,.2,1,2.5,5):
            for angle in (0,.15,1.3):
                k=grid_kernel(f,angle,target)
                y,x=np.indices(k.shape)-len(k)//2
                self.assertAlmostEqual(float(k.sum()),1,places=6)
                self.assertGreaterEqual(float(k.min()),0.)
                self.assertLess(abs(np.sum(x*k))+abs(np.sum(y*k)),1.e-6)
                self.assertAlmostEqual(float(np.sqrt(np.sum((x*x+y*y)*k))),target,places=5)
        with self.assertRaises(ValueError):grid_kernel(f,0,-1)

    def test_paired_schedule(self):
        self.assertEqual(len(jobs()),640)
        seeds=[]
        for q in jobs():
            seed,a,b=schedule(q)
            self.assertEqual((len(a),len(b)),(9,14))
            seeds.extend(k[3] for k in a)
            seeds.extend(k[2] for k in b)
        self.assertEqual(len(seeds),len(set(seeds)))
        f=BASE/'examples/spacing/frozen.json'
        if f.is_file():self.assertEqual(json.loads(f.read_text())['hashes'],hashes())

    @unittest.skipUnless(DATA.is_file(),'No original RAR')
    def test_original_files(self):
        a=records(DATA)
        self.assertEqual(len(a),32)
        for e in range(1,9):
            f=a[5,e][2]
            for j in range(6,9):np.testing.assert_array_equal(f,a[j,e][2])
            self.assertGreater(dep(f)['axis_ratio'],1.)
            for target in (1,2.5,5):
                grid_kernel(f,e*.477,target)

if __name__=='__main__':unittest.main()
