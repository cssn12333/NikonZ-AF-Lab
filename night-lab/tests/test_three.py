import unittest, csv, json, tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from afnight.tri_target import Setup, presets, printable
from afnight.tri_optics import disc_kernel, motion_kernel, cv2, generate
from afnight.tri_vote import calibrate, classify
from afnight.tri_bench import cases, jobs, fingerprint, roll, stratum, match_audit
from afnight.tri_session import scan, session, record, classify_all, write

EX=Path(__file__).resolve().parents[1]/'examples'

def obs(a,b,c):
    return [dict(x=400+i*300,y=500,side=150,score=v,contrast=120,flags=[]) for i,v in enumerate((a,b,c))]

def refs():
    return {k:[obs(*v) for _ in range(3)]
            for k,v in zip(('near','center','far'),[(4,2,1),(2,4,2),(1,2,4)])}

class OpticsTest(unittest.TestCase):
    def test_projection(self):
        self.assertEqual(len(list(presets())),12)
        for s in presets():
            a,b=s.object_position(1),s.object_position(-1)
            self.assertTrue(a<s.center<b)
            self.assertAlmostEqual(1/a+1/b,2/s.center)
            for k in (-1,0,1):
                q=s.object_position(k)
                v,w=s.sensor_position(s.center),s.sensor_position(q)
                self.assertAlmostEqual(1/s.f_mm,1/q+1/w)
                self.assertAlmostEqual((1-v/w)*s.f_mm/s.aperture/s.pitch,4*k)
                self.assertAlmostEqual(s.blur_px(q,s.center),4*k)
                self.assertAlmostEqual(s.blur_px(q,q),0)
            cards=s.cards()
            self.assertAlmostEqual(-cards[0]['x_mm']/a,cards[2]['x_mm']/b,places=5)

    def test_invalid(self):
        for v in [(85,-2,4),(85,4,.085),(35,4,1000),(35,4,float('nan')),(35,1,1,0)]:
            with self.assertRaises(ValueError):Setup(*v).cards()

    def test_material(self):
        self.assertEqual((EX/'tri-target/print.html').read_text('utf8'),printable())
        with (EX/'tri-target/distances.csv').open(encoding='utf8') as f:
            table=list(csv.DictReader(f))
        for v,row in zip([v for p in presets() for v in p.cards()],table,strict=True):
            for k,n in v.items():
                self.assertEqual(n,row[k] if k=='card' else float(row[k]))

    def test_kernels(self):
        for k in [disc_kernel(0),disc_kernel(3.5,1,.9),motion_kernel(.8,.2),motion_kernel(8,1.34)]:
            self.assertTrue(np.all(k>=0))
            np.testing.assert_allclose(k,k[::-1,::-1],atol=1e-6)
            self.assertAlmostEqual(float(k.sum()),1,places=5)
        with self.assertRaises(ValueError):disc_kernel(-1)

class VoteTest(unittest.TestCase):
    def test_anchors(self):
        r=refs()
        c=calibrate(r)
        for i,k in enumerate(('near','center','far')):
            out=classify(r[k][0],c)
            for j in ('guarded','raw','calibrated'):self.assertEqual(out[j],k)
            self.assertAlmostEqual(out['index'],1-i)
        self.assertEqual(classify(obs(.6,1,.61),c)['reason'],'energy')
        self.assertEqual(classify(obs(1,2,3),None)['reason'],'no_calibration')

    def test_fixed_gain(self):
        r=refs()
        for stack in r.values():
            for q in stack:q[0]['score']*=10
        out=classify(r['center'][0],calibrate(r))
        self.assertEqual((out['raw'],out['guarded']),('near','center'))

    def test_bad_refuses(self):
        for kind in ('low','few','inverse','unstable'):
            r=refs()
            if kind=='few':r['far'].pop()
            if kind=='low':r['near']=r['center']
            if kind=='inverse':r['near'],r['far']=r['far'],r['near']
            if kind=='unstable':r['center']=[obs(1,2,4),obs(4,2,1),obs(2,4,2)]
            with self.assertRaises(ValueError):calibrate(r)
        for key,reason in (('x','placement'),('side','size'),('contrast','contrast')):
            q=obs(1,2,4)
            q[0][key]*=.35
            out=classify(q,calibrate(refs()))
            self.assertEqual((out['guarded'],out['reason']),('unknown',reason))
        for v in [float('nan'),-2,0,float('inf')]:
            with self.assertRaises(ValueError):classify(obs(v,1,2),None)

    def test_bench(self):
        self.assertEqual((len(list(cases())),len(jobs(16)),len(set(jobs(16)))),(163,216,216))
        self.assertEqual([stratum(a) for a in (0,.25,-.5)],['zero','weak','strong'])
        a=roll([('near',1),('center',1),('unknown',1),('far',1)])
        self.assertEqual(a['correct_pct'],25)
        self.assertEqual((a['held_center'],a['wrong_direction'],a['unknown']),(1,1,1))
        truth=obs(3,2,1)
        bad=obs(3,2,1)
        bad[1]['side']*=1.3
        self.assertFalse(match_audit(truth,truth))
        self.assertTrue(match_audit(bad,truth))
        stamp=EX/'tri-bench/frozen.json'
        if stamp.exists():self.assertEqual(json.loads(stamp.read_text('utf8'))['hashes'],fingerprint())

    def test_quality(self):
        rows=[]
        for label,k in (('NEAR','near'),('MF','center'),('FAR','far'),('A01','near')):
            for j in range(3):rows.append(dict(group=label,cards=refs()[k][j],flags=[]))
        rows[-1]['flags']=['noise']
        out=classify_all(rows)
        self.assertEqual(out['rows'][-1]['display'],'unknown')
        self.assertEqual(out['rows'][-2]['display'],'near')
        rows[0]['flags']=['weak_texture']
        out=classify_all(rows)
        self.assertTrue(out['warnings'])
        self.assertTrue(all(r['display']=='unknown' for r in out['rows']))

class Files(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)/'照片 原图'
        for n in ('NEAR','MF','FAR','A1','B01'):
            (self.base/n).mkdir(parents=True)
            for k in (1,10,2):(self.base/n/f'图{k}.jpg').touch()

    def test_scan(self):
        (self.base/'MF'/'图2.nef').touch()
        self.assertEqual([p.name for p in scan(self.base)['MF']],['图1.jpg','图2.jpg','图10.jpg'])
        (self.base/'A01').mkdir()
        with self.assertRaises(ValueError):scan(self.base)

    def test_require_ref_or_pair(self):
        (self.base/'B01').rename(self.base/'B03')
        with self.assertRaises(ValueError):scan(self.base)
        (self.base/'B03').rename(self.base/'B01')
        (self.base/'NEAR'/'图1.jpg').unlink()
        with self.assertRaises(ValueError):scan(self.base)

    def test_reject_copies(self):
        for p in self.base.rglob('*.jpg'):Image.new('L',(200,200),123).save(p)
        with self.assertRaisesRegex(ValueError,'完全重复'):session(self.base)

    def test_report(self):
        img,_=generate(Setup(35,4,1.8),0,517,ss=1,rig=22)
        name='</script><script>alert(1)</script>'
        r=record('A01',name,img,True)
        self.assertEqual(len(r['chips']),3)
        out=classify_all([r],synthetic=True)
        self.assertEqual(out['rows'][0]['display'],'unknown')
        page=write(out,self.base.parent/'out')
        self.assertNotIn(name,page.read_text('utf8'))
        self.assertNotIn('"chips"',page.with_name('readings.json').read_text('utf8'))
        with self.assertRaises(FileExistsError):write(out,page.parent)
        fail=record('A01','x',np.zeros_like(img))
        self.assertEqual(classify_all([fail])['rows'][0]['reason'],'localization')

if __name__=='__main__':unittest.main()
