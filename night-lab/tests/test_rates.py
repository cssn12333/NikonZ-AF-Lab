from fractions import Fraction as F
from itertools import product
import tempfile,unittest
from pathlib import Path
from afnight import rates as g,rates_phase as p,rates_stats as s,rates_view as v


class Rates(unittest.TestCase):
    def test_stationary_and_controller_equivalence(self):
        for fps,delay in product([7,8],[30,80]):
            t=list(range(g.CLOCK//fps,27*g.STEP+1,g.CLOCK//fps))
            lag=delay*g.CLOCK//1000
            seq=[(0,F(3))]*28
            self.assertEqual(g.motion(seq,fps,lag,F(".28")),[(F(1,3),)*4]*len(t))
            seq=[(0,F(4)-F(i,13)) for i in range(28)]
            paths=g.motion(seq,fps,lag,g.d.CAP)
            for ind in [0,1]:
                self.assertEqual([row[ind] for row in paths],list(g.d.control(seq,t,lag,bool(ind))))

    def test_constant_q_linear(self):
        # Constant slope with ample travel. The ramp synchronises after the start.
        step=F(1,800)
        points=[(0,1/(F(1,4)+i*step)) for i in range(129)]
        for fps,ms in product((7,8),(30,80)):
            paths=g.motion(points,fps,ms*g.CLOCK//1000,F("2"))
            for k,row in enumerate(paths[2:],3):
                desired=F(1,4)+F(k*16,fps)*step
                self.assertEqual(row[3],desired)
                self.assertEqual(row[2],desired)
                self.assertGreater(row[1],desired)
                self.assertLess(row[0],desired)

    def test_fast_overshoots(self):
        # Doubling a cap can make a premature arrival worse.
        points=[(0,1/(F(1,4)+i*F(1,64))) for i in range(18)]
        a=g.motion(points,8,420,F(".28"))
        b=g.motion(points,8,420,F(".56"))
        actual=F(1,4)+F(12,64)
        self.assertLess(abs(a[5][1]-actual),abs(b[5][1]-actual))
        self.assertEqual(b[5][3],actual)

    def test_prevent_leakage(self):
        seq=[(0,F(3)-F(i,100)) for i in range(65)]
        other=seq[:16]+[(0,F(8))]*49
        for fps,ms in product((7,8),(30,80)):
            delay=ms*g.CLOCK//1000
            before=(16*g.STEP+delay)//(g.CLOCK//fps)
            a,b=[g.motion(path,fps,delay,F("0.56")) for path in (seq,other)]
            self.assertEqual(a[:before],b[:before])
            self.assertNotEqual(a,b)

    def test_exposure_order(self):
        seq=[(F(1,2),F(5)-F(i,26)) for i in range(81)]
        for fps,ms,cap in product((7,8),(30,80),("0.07","0.28","1.68")):
            slow=g.motion(seq,fps,ms*g.CLOCK//1000,F(cap))
            direct=p.paths([(float(x),float(y)) for x,y in seq],fps,ms,float(cap),0,False)
            self.assertEqual(len(slow),len(direct))
            for u,(_,_,w) in zip(slow,direct,strict=True):
                for i,j in zip(u,w,strict=True):self.assertAlmostEqual(float(i),j,places=11)
            sizes=[len(p.paths(seq,fps,ms,float(cap),t)) for t in p.SHIFTS]
            self.assertEqual(len(set(sizes)),1)

    def test_plan_tables_and_landing(self):
        self.assertEqual(g.verify(g.ROOT),dict(rows=14976,prior_matches=576,segments=72))
        with tempfile.TemporaryDirectory() as tmp:
            for stem,rows in zip(("grid","pairs","edges"),s.tables(g.ROOT),strict=True):
                target=Path(tmp)/(stem+".csv")
                g.r.save(target,rows)
                self.assertEqual(target.read_bytes(),(g.ROOT/target.name).read_bytes())
        self.assertEqual((g.ROOT/"index.html").read_text("utf8"),v.build())
        self.assertEqual(len(g.read(g.ROOT/"phase.csv")),512)

    def test_counts(self):
        for r in g.read(g.ROOT/"phase.csv"):
            self.assertEqual(int(r["shots"]),sum(int(r[k]) for k in ("hits","near","far")))
            self.assertEqual(int(r["visible"]),sum(int(r[k+"_in"]) for k in ("hits","near","far")))
        vals=[r for r in g.read(g.ROOT/"pairs.csv") if all(r[k]==v for k,v in
              dict(split="additional",fps="7",lag="30",mm="85",aperture="1.8",slow="ramp",fast="secant").items())]
        self.assertEqual(len(vals),1)
        self.assertEqual((vals[0]["slow_count"],vals[0]["fast_count"],vals[0]["n"]),("725","588","942"))
