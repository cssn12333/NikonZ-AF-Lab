import json,unittest
from pathlib import Path
import numpy as np
from afnight.reblur import align,kernels,residuals,read,curve,cv2
from afnight.reblur_bench import kernel,batch,stamp,FLAVORS,CFG,reference_family
from afnight.reblur_stats import decisions


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv2.setNumThreads(1)
        cls.tex=np.random.default_rng(1).integers(10,220,(68,68),dtype=np.uint8)

    def test_geometry(self):
        self.assertEqual(curve(1,2,1),0)
        self.assertEqual(curve(0,0,0),0)
        d=np.roll(self.tex,(1,-3),axis=(0,1))
        r=read(self.tex,d)
        self.assertLess(abs(r.dx+3)+abs(r.dy-1),.12)
        self.assertEqual(r.shape,'none')
        self.assertEqual(read(self.tex,self.tex).shape,'none')
        self.assertEqual(read(self.tex,np.zeros_like(self.tex)).reason,'texture')
        with self.assertRaises(ValueError):read(self.tex[:40],self.tex)

    def test_ols(self):
        b=np.arange(6,dtype=float)
        a=np.stack((b,b*2+2,b[::-1],b*0))
        errors,gain=residuals(a,b)
        np.testing.assert_allclose(errors,[0,0,1,1],atol=1.e-7)
        np.testing.assert_allclose(gain,[1,.5,-1,0],atol=1.e-7)

    def test_kernels(self):
        self.assertEqual(len(kernels()),43)
        for _,_,k in kernels():
            self.assertAlmostEqual(float(k.sum()),1,places=5)
            self.assertGreaterEqual(float(k.min()),0)
        for k in reference_family(np.random.default_rng(199)).values():
            self.assertAlmostEqual(float(k.sum()),1,places=5)
        with self.assertRaises(ValueError):kernel([0],[99])

    def test_exact_collision(self):
        # Exactly the same displacement measure can be called a static blur
        # kernel or the dwell times of translations for a pinhole image.
        k=kernel([0,1,-1,0,0],[0,0,0,1,-1])
        a=self.tex.astype(np.float64)
        p=cv2.filter2D(a,-1,k)
        q=(a+np.roll(a,1,0)+np.roll(a,-1,0)+np.roll(a,1,1)+np.roll(a,-1,1))/5
        np.testing.assert_allclose(p[2:-2,2:-2],q[2:-2,2:-2],atol=1.e-5)
        u=np.rint(p).astype(np.uint8)
        w=np.rint(q).astype(np.uint8)
        np.testing.assert_array_equal(u[2:-2,2:-2],w[2:-2,2:-2])
        self.assertEqual(read(self.tex,u),read(self.tex,w))

    def test_mismatch_design(self):
        x=list(batch(self.tex,111,2))
        self.assertEqual([v[0] for v in x],FLAVORS)
        self.assertEqual(len({(r[-1],r[-2]) for r in x}),1)
        for a,b in zip(x,batch(self.tex,111,2)):
            np.testing.assert_array_equal(a[2],b[2])
            np.testing.assert_array_equal(a[1],x[0][1])
        self.assertEqual(read(x[4][1],x[4][2]).shape,'round')
        self.assertEqual(read(x[5][1],x[5][2]).shape,'line')

    def test_protocol(self):
        t=[dict(profile=p,scope='all',n=100,round=70 if p=='round' else 10,line=60 if p=='line' else 0,
                unknown=25) for p in FLAVORS]
        self.assertTrue(decisions(t)['all_pass'])
        t[4]['round']=69
        self.assertEqual(decisions(t)['passed'],8)
        f=Path(__file__).resolve().parents[1]/'examples/reblur/frozen.json'
        if f.exists():self.assertEqual(json.loads(f.read_text('utf8')),stamp())

if __name__=='__main__':unittest.main()
