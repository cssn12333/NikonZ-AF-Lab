import unittest, json, csv, gzip
from pathlib import Path
from collections import Counter
import numpy as np

from afnight.witness import altered, relative, require_two, stimuli, jobs, top_three, fingerprint
from afnight.witness_stats import checked, interval
from afnight import spacing, spacing_stats as stats

EX=Path(__file__).resolve().parents[1]/'examples'


class WitnessTest(unittest.TestCase):
    def test_label_change_only_to_unknown(self):
        for v in ('unknown','center'):
            self.assertEqual(require_two(v,None),v)
            self.assertEqual(require_two(v,(3.,.05)),v)
        self.assertEqual(require_two('near',(1.08,1/1.08)),'near')
        self.assertEqual(require_two('far',(.7,1.19)),'far')
        for v in ('near','far'):
            for ratios in (None,(.32,1.),(.1,.23),(5.,1.2)):
                self.assertEqual(require_two(v,ratios),'unknown')
        with self.assertRaises(ValueError):require_two('near',(float('inf'),.2))

    def test_select(self):
        def sample(x):
            return dict(id=x,cards=[dict(score=x*k) for k in (1.,.5,2.)])
        trial=[sample(i) for i in (1,2,3,50)]+[dict(cards=None)]
        selected=top_three(trial)
        self.assertEqual([r['id'] for r in selected],[50,3,2])
        self.assertEqual(relative(sample(3)['cards'],selected),(1.,1.))
        self.assertIsNone(relative(None,selected))
        self.assertIsNone(relative(sample(3)['cards'],trial))

    def test_side(self):
        image=np.tile(np.arange(66,dtype=np.uint8)%2*255,(49,1))
        for side in (0,2):
            values=dict(altered(image,side,.5,1.04))
            for cond in ('dim_one','soft_one','joint'):
                got=values[cond]
                self.assertTrue(np.array_equal(got[:,22:44],image[:,22:44]))
                self.assertEqual(np.any(got[:,:22]!=image[:,:22]),side==0)
                self.assertEqual(np.any(got[:,44:]!=image[:,44:]),side==2)
            self.assertTrue(np.any(values['soft_all']!=image))
            self.assertEqual(int(values['clean'].max()),255)
        with self.assertRaises(ValueError):list(altered(image,1,.5,1.04))

    def test_exposures(self):
        self.assertEqual(len(jobs()),256)
        self.assertFalse(set(jobs())&set(jobs(True)))
        seen=set()
        for job in jobs():
            seed,bias,refs,q=stimuli(job)
            self.assertTrue(.23<=abs(bias)<=.47)
            self.assertEqual(len(q),18)
            for x,y in zip(refs['centered'],refs['biased']):
                self.assertEqual(x[2],y[2])
                self.assertAlmostEqual(x[1]+bias,y[1])
            self.assertEqual(len(refs['sweep']),9)
            exposure={v[2] for values in refs.values() for v in values}
            exposure.update(v[2] for v in q)
            self.assertEqual(len(exposure),36)
            self.assertFalse(seen&exposure)
            seen.update(exposure)
        self.assertEqual(len(seen),9216)
        with self.assertRaises(ValueError):checked([],jobs()[0])

    def test_resampling(self):
        s=np.ones((4,64))*.125
        self.assertEqual(set(interval(s).values()),{12.5})
        with self.assertRaises(ValueError):interval(s.T)

    @unittest.skipUnless((EX/'witness/query.csv.gz').exists(),'No full witness archive')
    def test_frozen(self):
        folder=EX/'witness'
        self.assertEqual(json.loads((folder/'frozen.json').read_text())['hashes'],fingerprint())
        with gzip.open(folder/'query.csv.gz','rt',encoding='utf8',newline='') as f:
            inp=csv.DictReader(f)
            for job in jobs():
                block=[next(inp) for _ in range(270)]
                self.assertEqual(len(checked(block,job)),3)
            self.assertIsNone(next(inp,None))
        with (folder/'summary.csv').open(encoding='utf8') as f:
            rows=[r for r in csv.DictReader(f) if r['setup']=='pooled']
        self.assertEqual(len(rows),90)
        self.assertEqual(sum(int(v['total']) for v in rows),138240)
        self.assertEqual(set(int(v['total']) for v in rows if v['bucket']=='zero'),{512})


class SpacingTest(unittest.TestCase):
    def test_balanced(self):
        data={job:float(job[0]) for job in spacing.jobs()}
        arr=stats.footprint(data)
        self.assertEqual(arr.shape,(4,8,20))
        self.assertEqual(set(stats.intervals(arr).values()),{150.})
        data.pop(spacing.jobs()[0])
        with self.assertRaises(ValueError):stats.footprint(data)
        with self.assertRaises(ValueError):stats.intervals(np.ones((4,20,8)))

    def test_thresholds(self):
        a=dict(total=100,correct=90,wrong_direction=1)
        z=dict(total=20,wrong_direction=1,unknown=2)
        self.assertTrue(all(stats.eligible(a,z).values()))
        a.update(correct=89,wrong_direction=2)
        z.update(wrong_direction=2,unknown=3)
        self.assertFalse(any(stats.eligible(a,z).values()))
        self.assertEqual([stats.bucket(x) for x in [-2,-1,0,1,2]],
                         ['strong','small','zero','small','strong'])

    def test_schedule_check(self):
        job=spacing.jobs()[5]
        s,k,r=job
        _,_,q=spacing.schedule(job)
        rows=[dict(setup=s,motion=k,rep=r,display='unknown',guarded='near',cal='1',
                   flux=.97,gap=g,demand=d,sample=j,seed=z,rms=b)
              for g in spacing.GAPS for d,j,z,_ in q for b in spacing.BLURS]
        self.assertEqual(len(stats.verify(rows,job)),3)
        rows[0]['display']='far'
        with self.assertRaises(ValueError):stats.verify(rows,job)
        rows[0]['display']='near'
        rows[0]['seed']+=1
        with self.assertRaises(ValueError):stats.verify(rows,job)

    @unittest.skipUnless((EX/'spacing/query.csv.gz').exists(),'No full spacing archive')
    def test_rows(self):
        tally=Counter()
        with gzip.open(EX/'spacing/query.csv.gz','rt',encoding='utf8',newline='') as f:
            reader=csv.DictReader(f)
            for job in spacing.jobs():
                block=[next(reader) for _ in range(168)]
                stats.verify(block,job)
                tally.update((a['gap'],a['rms']) for a in block)
            self.assertIsNone(next(reader,None))
        self.assertEqual(len(tally),12)
        self.assertEqual(set(tally.values()),{8960})


if __name__=='__main__':unittest.main()
