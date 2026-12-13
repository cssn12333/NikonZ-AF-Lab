import json, unittest
from pathlib import Path

import numpy as np
from afnight.wave import monochrome, polychrome, render, stand, PROFILES, cv2
from afnight.wave_run import jobs, stimuli, hashes, CFG
from afnight.wave_stats import pairs_for_zero, bootstrap, audit_group, peak
from afnight.tri_read import measure
from afnight.tri_bench import match_audit
from afnight.tri_target import Setup


class Wave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cv2.setNumThreads(1)

    def test_flux_symmetry(self):
        for n in (1.8,4.2):
            for d in (0,1,4,8):
                a,q=monochrome(d,n,5.94)
                b,s=monochrome(-d,n,5.94)
                self.assertAlmostEqual(a.sum(),1,places=6)
                self.assertTrue((a>=0).all() and .98<q<1.00001)
                np.testing.assert_allclose(a,b,atol=3e-7)
                np.testing.assert_allclose(a,a[::-1,::-1],atol=3e-7)
                self.assertAlmostEqual(s,q,6)
                if d>=4:
                    x,y=np.meshgrid(np.arange(-18,19)/2,np.arange(-18,19)/2)
                    self.assertGreater(a[np.hypot(x,y)<=d/2+.5].sum(),.9)

    def test_aberrations_break_the_tie(self):
        def get(d,s):
            return monochrome(d,4.,5.94,wave=(s,0,0))[0]
        hi,lo=get(3,.21),get(-3,.21)
        self.assertGreater(np.abs(hi-lo).sum(),.15)
        np.testing.assert_allclose(hi,get(-3,-.21),atol=3e-7)

    def test_limits(self):
        for d,n in ((0,-2),(float('nan'),1),(0,0)):
            with self.assertRaises(ValueError):monochrome(d,n,5.94)
        with self.assertRaises(ValueError):monochrome(1,4,5,grid=15)
        with self.assertRaises(ValueError):stand(10,'seen')

    def test_registered_seeds(self):
        primary=[v for v in jobs() if v[2]==CFG['grid']]
        seeds=[s[1] for j in primary for s in stimuli(j)]
        self.assertEqual((len(primary),len(jobs())),(288,312))
        self.assertEqual(len(seeds),len(set(seeds)))
        self.assertTrue(all(list(stimuli((i,0,256)))==list(stimuli((i,0,512))) for i in range(12)))
        path=Path(__file__).resolve().parents[1]/'examples/wave/frozen.json'
        if path.exists():
            freeze=json.loads(path.read_text('utf8'))
            self.assertFalse(freeze['quick'])
            self.assertEqual(freeze['hashes'],hashes())

    def test_crossover(self):
        a=stand(114,'field')
        b=stand(114,'missed_ref')
        self.assertTrue(.23<=abs(b['bias'])<=.47)
        s=Setup(35,4,1.8)
        gray,truth,energy=render(s,.5,a,500)
        other,_,_=render(s,.5,b,500)
        np.testing.assert_array_equal(gray,other)
        self.assertGreater(energy,.90)
        cards=measure(gray)
        self.assertFalse(match_audit(cards,truth))
        self.assertTrue(0<cards[0]['score']<1)
        self.assertEqual(stand(114,'ideal')['spherical'],0)


class Review(unittest.TestCase):
    def test_crossover_rejects_unequal(self):
        x=dict(seed=45,step=0,status='ok',flags=[],energy=.1,raw='near',guarded='center')
        y={**x,'guarded':'far'}
        self.assertEqual(pairs_for_zero([x],[y],'guarded'),([('center','far')],1))
        with self.assertRaises(ValueError):pairs_for_zero([x],[{**y,'seed':46}],'guarded')
        with self.assertRaises(ValueError):pairs_for_zero([],[],'guarded')

    def test_bootstrap(self):
        pairs={(0,1):0,(0,2):1,(1,1):1,(1,2):1}
        r=bootstrap(pairs)
        self.assertEqual(r['delta_pp'],75)
        self.assertEqual((r['lower_pp'],r['upper_pp']),(50,100))
        self.assertEqual(r,bootstrap(pairs))

    def test_boundaries(self):
        a=dict(method='guarded',profile='ideal',bucket='strong',total=100,correct=90,wrong_direction=1)
        b=dict(method='guarded',profile='ideal',bucket='zero',total=100,wrong_direction=5,unknown=10)
        self.assertTrue(audit_group([a,b],'ideal')['all_pass'])
        b['unknown']=11
        self.assertEqual(audit_group([a,b],'ideal')['passed'],3)

    def test_center_peak(self):
        q=[{'step':s,'energy':v} for s,v in ((0,5),(0,1),(1,4),(1,4))]
        self.assertEqual(peak(q),1)
        q[-1]['energy']=2
        self.assertIsNone(peak(q))
        q[0]['energy']=None
        self.assertIsNone(peak(q))

if __name__=='__main__':unittest.main()
