import csv, gzip, json, unittest
from pathlib import Path
import numpy as np
from afnight import reseat as design, reseat_stats as stats
from afnight import witness


class FixedReferenceTest(unittest.TestCase):
    def test_no_peeking(self):
        def row(step,value):
            return {'step':step,'cards':[{},dict(score=value),{}]}
        cases=[row(1,.5),row(0,.4),row(-1,.5),{'cards':None}]
        self.assertEqual(design.rank(cases),[0,2,1])
        for item in cases:item['step']=np.nan
        self.assertEqual(design.rank(cases),[0,2,1])
        self.assertEqual(design.rank([{'cards':None}]),[])

    def test_seed_separation(self):
        self.assertEqual(len(design.jobs()),512)
        self.assertFalse(set(design.jobs())&set(design.jobs(True)))
        occupied=set()
        rigs=set()
        def add(ids):
            self.assertFalse(occupied.intersection(ids))
            occupied.update(ids)
        def old(seed,refs,q):
            self.assertNotIn(seed,rigs)
            rigs.add(seed)
            a={x[2] for rows in refs.values() for x in rows}
            self.assertEqual(len(a),18)
            add(a)
            add([x[2] for x in q])
        for j in witness.jobs()+witness.jobs(True):
            seed,_,refs,q=witness.stimuli(j)
            old(seed,refs,q)
        for j in design.jobs()+design.jobs(True):
            seed,_,refs,q,base,probe,disp=design.schedule(j)
            self.assertLessEqual(abs(disp),.2)
            old(seed,refs,q)
            add(range(base,base+5))
            add(range(probe,probe+10))

    def test_criteria(self):
        v={('pooled','locked','zero'):dict(total=100,unknown=10,wrong_direction=5),
           ('pooled','locked','strong'):dict(total=100,correct=90,wrong_direction=1),
           ('pooled','mixed','strong'):dict(total=100,correct=60)}
        self.assertTrue(all(stats.assess(v,487).values()))
        v['pooled','locked','zero']['unknown']+=1
        v['pooled','mixed','strong']['correct']+=1
        self.assertEqual(sum(stats.assess(v,486).values()),3)

    def test_matched_delta(self):
        self.assertEqual(set(stats.effects(np.full((4,128),-.375)).values()),{-37.5})
        with self.assertRaises(ValueError):stats.effects(np.ones((4,16)))
        with self.assertRaises(ValueError):stats.check([],design.jobs()[0])

    @unittest.skipUnless((design.PLAN.parent/'query.csv.gz').is_file(),'Full data are optional')
    def test_replay(self):
        base=design.PLAN.parent
        self.assertEqual(json.loads((base/'frozen.json').read_text('utf8'))['hashes'],design.hashes())
        with gzip.open(base/'query.csv.gz','rt',encoding='utf8',newline='') as f:
            rows=csv.DictReader(f)
            for job in design.jobs():stats.check([next(rows) for _ in range(100)],job)
            self.assertIsNone(next(rows,None))
        with (base/'summary.csv').open(encoding='utf8') as f:
            data=[r for r in csv.DictReader(f) if r['setup']=='pooled']
        n={a:sum(int(r['total']) for r in data if r['arm']==a) for a in design.ARMS}
        self.assertEqual(set(n.values()),{10240})

if __name__=='__main__':unittest.main()
