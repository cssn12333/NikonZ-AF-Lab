import unittest,tempfile
from pathlib import Path
from fractions import Fraction as F
import numpy as np
from afnight import lead as x,lead_stats as stats


class LeadTests(unittest.TestCase):
    def test_recent_only(self):
        q=np.linspace(.25,.5,65)[:,None]
        original=x.positions(q,7,30)
        altered=q.copy()
        altered[23:]=.8
        result=x.positions(altered,7,30)
        count=int((23/16+.03)*7)
        np.testing.assert_array_equal(original[:count],result[:count])
        self.assertFalse(np.array_equal(original[count:],result[count:]))

    def test_constant_slope(self):
        for n in (2,3,4):
            q=.3+.01*np.arange(n)[:,None]
            end=float(q[-1,0])
            expected=[end+.015]*3+[end+.02]*2
            np.testing.assert_allclose(x.forecasts(q,1.5)[:,0],expected)
        with self.assertRaises(ValueError):x.forecasts(np.ones((5,1)),1)

    def test_fit_matches_full_design(self):
        a=np.random.default_rng(333).uniform(.2,.5,size=(4,17))
        design=np.stack([np.ones(4),np.arange(-3,1)],axis=1)
        coef=np.linalg.lstsq(design,a,rcond=None)[0]
        for h in (1.48,2.28):
            actual=x.forecasts(a,h)
            for row,c in [(2,h),(4,h+.5)]:
                expected=np.maximum(0,np.array([1,c])@coef)
                np.testing.assert_allclose(actual[row],expected,atol=1.e-14)

    def test_response_and_command_match(self):
        q=np.random.default_rng(71).uniform(.23,.29,size=(42,13))
        for fps,ms in ((7,30),(8,80)):
            got=x.positions(q,fps,ms)
            ref=x.l.series(q,fps,ms)
            for k in range(2):
                np.testing.assert_allclose(got[:,:,:,k],ref[:,:,:,(1,3)[k]],atol=1.e-14)

    def test_stop_sequence(self):
        rows=x.synthetic()
        self.assertEqual(len(rows),210)
        def checks(kind,rule):
            return "".join(str(r["hit"]) for r in rows if r["kind"]==kind and r["method"]==rule and r["cap"]=="0.28")
        self.assertEqual(checks("stop","lead4"),"0011111")
        self.assertEqual(checks("stop","lead2"),"0111111")
        self.assertEqual(checks("continue","lead4"),"1111111")
        self.assertEqual(checks("reverse","lead4"),"0000111")

    def test_summary(self):
        grid,pairs=stats.audit(x.ROOT)
        cases=[r for r in pairs if r["run"]=="pooled"]
        self.assertEqual(len(cases),192)
        self.assertEqual(sum(r["conditional_reversal"] for r in cases),64)
        self.assertEqual(sum(r["lead4"]>r["fast_lead4"] for r in cases),0)
        item=next(r for r in cases if tuple(r[k] for k in stats.CONDITION)==stats.PRIMARY)
        self.assertEqual([item[k] for k in ["shots","wins","ties","losses","conditional_reversal"]],[937,30,0,6,True])
        with tempfile.TemporaryDirectory() as t:
            for name,data in (("grid",grid),("pairs",pairs),("stop",x.synthetic())):
                file=Path(t)/(name+".csv")
                x.l.g.r.save(file,data)
                self.assertEqual(file.read_bytes(),(x.ROOT/file.name).read_bytes())
