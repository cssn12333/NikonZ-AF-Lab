"""纹理方向代理的解析对照和公开结果复核。"""
from __future__ import annotations
import csv
import json
import math
import unittest
import xml.etree.ElementTree as etree
import numpy as np
from afnight.orient import (CFG, PLAN, N, GRID, PHASES, clean, draws, estimate, observe,
                            pupil, target, views)
from afnight.orient_run import changes, cls, hashes, statistics

OUT = PLAN.parent


def records(name):
    with (OUT/name).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


class Geometry(unittest.TestCase):
    def test_projection(self):
        for c in (0., .5, 1/math.sqrt(2), math.sqrt(.75), 1.):
            t,w = pupil(c,32)
            self.assertTrue(np.all(np.abs(t)<=1))
            self.assertTrue(np.all(w>0))
            self.assertAlmostEqual(float(w.sum()),1,places=12)
            self.assertAlmostEqual(float(t@w),4*c/(3*math.pi),places=12)
            self.assertAlmostEqual(float((t*t)@w),.25,places=12)
            self.assertAlmostEqual(float(2*(3*math.pi/8)*(t@w)),c,places=12)

    def test_period_collision(self):
        # 位移相差一周期，给定纹理平移半周期，两幅采样图完全相同。
        u = np.arange(-12,12,.03125)
        for sign in (-1,1):
            a=target(u+sign*3.25/2, "repeat", .4)
            b=target(u-3+sign*(-2.75)/2, "repeat", .4)
            np.testing.assert_allclose(a,b,rtol=0,atol=2e-15)

    def test_tangent_and_reversal(self):
        for order in (0,32):
            for axis,deg in (("x",90),("y",0)):
                a=clean(deg,axis,"edge",.4,2.3,order)
                np.testing.assert_allclose(a[:,0],a[:,1],atol=1e-13)
            for tex in ("edge","repeat"):
                a=clean(30,"x",tex,.4,1.7,order)
                b=clean(30,"x",tex,.4,-1.7,order)
                np.testing.assert_allclose(a,b[:,::-1],rtol=0,atol=1e-13)
                self.assertTrue(np.all((a>=0)&(a<=1)))

    def test_rotating_both_axes(self):
        for order in (0,32):
            a=clean(0,"x","edge",.4,-1.75,order)
            b=clean(90,"y","edge",.4,-1.75,order)
            np.testing.assert_allclose(a,b.swapaxes(-2,-1),rtol=0,atol=1e-13)

    def test_truth(self):
        observed=[]
        for block in range(CFG["blocks"]):
            rows=list(draws(block))
            (_,s,_),(_,t,_),(_,w,_),(_,v,_),(_,zero,_) = rows
            self.assertEqual((s+t,w+v,zero),(0,0,0))
            self.assertTrue(.8<=s<3.8 and .12<=w<.48)
            observed += [s,w]
        self.assertEqual(len(set(observed)),48)
        self.assertTrue(all(x not in GRID for x in observed))


class Estimator(unittest.TestCase):
    def test_signed_pitch(self):
        # 独立构造恒定亮度阶跃的整数平移，前向差分是单个脉冲。
        for pitch in (1,2):
            for d in (-4,-2,0,2,4):
                x=np.arange(N//pitch)*pitch
                pair=np.stack([x>=18, x>=18+d]).astype(float)[None,:,None,:]
                raw,out,code,*_ = estimate(pair,pitch)
                self.assertEqual((raw.item(),out.item(),code.item()),(d,d,0))

    def test_filter_and_no_signal(self):
        x=np.ones((1,2,5,N))
        _,_,reject,bins,*_=estimate(x,1)
        self.assertEqual((reject.item(),bins.item()),(1,0))
        with self.assertRaises(ValueError):
            estimate(x,2)
        with self.assertRaises(ValueError):
            estimate(x*np.nan,1)

    def test_explicit_spectral_shift(self):
        # 对照路径逐频计算 DFT 和相位内积，不调用 FFT。
        a=clean(30,"y","bars",.4,-1.61)
        for key in CFG["sampling"]:
            x,pitch=views(a,"y",key)
            x=x[2]
            n=x.shape[-1]
            f=np.arange(1,n//2)
            analysis=np.exp(-2j*np.pi*np.outer(np.arange(n-1),f)/n)
            l,r=(np.diff(x,axis=-1)*np.hanning(n-1))@analysis
            power=(l.conj()*r).sum(axis=0)
            score=np.cos(np.angle(power)[:,None]+2*np.pi*np.outer(f,GRID)/(n*pitch)).mean(axis=0)
            self.assertEqual(GRID[score.argmax()],estimate(x[None],pitch)[0].item())

    def test_reproduced_alias(self):
        _,d,noise=next(draws(1))
        values=observe(clean(90,"y","repeat",.4,d)+noise*.008,"y")
        self.assertEqual(values.shape,(3,len(PHASES),6))
        self.assertGreater(d,3.2)
        self.assertEqual(tuple(values[0,0,1:3]),(-2.8,0))

    def test_denominators(self):
        r=statistics([(None,.5,"bins"),(.1,2,"ok"),(-.2,.15,"ok"),(.25,.25,"ok")])
        self.assertEqual([r[k] for k in ("n","hit","opposite","center","correct_sign","reject")],
                         [4,1,1,1,1,1])
        self.assertEqual(cls(-.10),0)
        self.assertEqual(statistics([(None,0,"peak")])["p90_abs"],None)
        z=changes([[1,-1],[None,-1],[None,None],[.5,1]])
        self.assertEqual([z[k] for k in ("n","all_accepted","class_change","flipped","span_gt_half")],
                         [4,2,2,1,1])


class Output(unittest.TestCase):
    def test_freeze(self):
        self.assertEqual(json.loads((OUT/"frozen.json").read_text("utf8"))["hashes"],hashes())

    def test_reconcile(self):
        rows=records("summary.csv")
        self.assertEqual(len(rows),1200)
        for r in rows:
            self.assertEqual(int(r["n"]),sum(int(r[k]) for k in ("correct_sign","opposite","center","false_zero","reject")))
            self.assertEqual(int(r["reject"]),sum(int(r[k]) for k in ("bins","boundary","peak","rival")))
            self.assertLessEqual(int(r["hit"]),int(r["accepted_n"]))
        for m in ("guard","raw"):
            for model,n in (("point",172800),("half",17280)):
                self.assertEqual(sum(int(r["n"]) for r in rows if r["method"]==m and r["model"]==model),n)
        self.assertEqual(len(records("axis.csv")),120)
        self.assertEqual(len(records("stability.csv")),160)
        self.assertEqual(len(records("contrasts.csv")),4)
        for name in ("alias","orientation"):
            root=etree.parse(OUT/(name+".svg")).getroot()
            self.assertEqual(root.tag,"{http://www.w3.org/2000/svg}svg")

if __name__=="__main__":
    unittest.main()
