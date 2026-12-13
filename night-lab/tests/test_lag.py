import math, tempfile, unittest
from fractions import Fraction as F
from pathlib import Path
import numpy as np
from afnight import lag as l,lag_stats as stats


class LagTest(unittest.TestCase):
    def test_fixed(self):
        _,y=l.follow(3.,1.,0.,0.,.13,.05)
        self.assertAlmostEqual(y,3.-2.*math.exp(-.13/.05))

    def test_ramp(self):
        for sign in (1,-1):
            for dt in (.001,.02,.08):
                x,y=l.follow(2.,2.,sign,.2,dt,.01)
                self.assertAlmostEqual(x,2.+sign*dt)
                self.assertAlmostEqual(y,x-sign*.01*(1-math.exp(-dt/.01)))

    def test_semigroup_with_stop(self):
        a,b=l.follow(.24,.19,-.3,.02,.07,.03125)
        c,d=l.follow(.24,.19,-.3,.02,.01,.03125)
        e,f=l.follow(c,d,-.3,.01,.06,.03125)
        self.assertAlmostEqual(a,e)
        self.assertAlmostEqual(b,f)
        self.assertAlmostEqual(b,a+(.19-.24)*math.exp(-.07/.03125)+.3*.03125*(1-math.exp(-.02/.03125))*math.exp(-.05/.03125))

    def test_measurement_pairing(self):
        path=[(F(0),F(4))]*42
        q=l.observations(path,0,1)
        self.assertTrue(np.all(q[0]==.25))
        self.assertTrue(np.all(q[:,0]==.25))
        self.assertTrue(np.allclose((q[:,1:65]-.25)*8.,(q[:,65:]-.25)*3.))
        self.assertFalse(np.array_equal(q,l.observations(path,1,1)))
        a=l.series(q,7,30)
        np.testing.assert_allclose(a[...,0],.25)
        b=q.copy();b[17:]+=.10
        n=int((17/16+.03)*7)
        alter=l.series(b,7,30)
        np.testing.assert_array_equal(a[:n],alter[:n])
        self.assertFalse(np.array_equal(a,alter))

    def test_zero_response_baseline(self):
        points=[(F(0),F(3)+F((i-15)**2,300)) for i in range(35)]
        data=l.observations(points,1,3)
        for fps,delay in [(7,30),(8,80)]:
            got=l.series(data,fps,delay)
            for idx,cap in enumerate(l.C["cap"]):
                exact=l.g.motion(points,fps,delay*14,F(cap))
                np.testing.assert_allclose(got[:,0,idx,:,0],np.asarray(exact,float),rtol=0,atol=1.e-13)

    def test_archived_results(self):
        grid,pairs=stats.audit(l.ROOT)
        self.assertEqual(len(grid),1536)
        self.assertEqual(len(pairs),780)
        primary=[r for r in pairs if [r[k] for k in ("fps","delay","mm","aperture","tau_ms","sd","run","slow","fast")]
                 ==["7","30","85","1.8","31.25","0.0015","pooled","ramp","secant"]]
        self.assertEqual(len(primary),1)
        e=primary[0]
        self.assertEqual((e["wins"],e["ties"],e["losses"]),(0,0,36))
        self.assertEqual((e["slow_hits"],e["fast_hits"],e["draws"],e["exposures"]),(18595,29186,64,951))
        with tempfile.TemporaryDirectory() as t:
            for name,rows in (("grid",grid),("pairs",pairs)):
                dst=Path(t)/(name+".csv")
                l.g.r.save(dst,rows)
                self.assertEqual(dst.read_bytes(),(l.ROOT/dst.name).read_bytes())
