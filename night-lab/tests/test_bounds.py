"""Brute force independent checks on tiny sessions; no photography required."""
import csv, json, itertools, tempfile, unittest
from fractions import Fraction
from statistics import median
from pathlib import Path
from afnight import bounds as b


def session(data):
    m={"schema":1,"demo":True,"session":"demo","records":[]}
    l={"schema":1,"session":"demo","finished":True,"marks":{}}
    for i,arms in enumerate(data,1):
        for a,marks in zip("AB",arms,strict=True):
            for j,x in enumerate(marks,1):
                k=f'F{len(m["records"])+1:03}'
                m["records"].append(dict(id=k,run=a+str(i),frame=j,breakBefore=False,pairVerified=True))
                l["marks"][k]=x
    return m,l


class TestBounds(unittest.TestCase):
    def test_all_short_tables(self):
        group=[(s,u,n) for n in range(1,6) for s in range(n+1) for u in range(n+1-s)]
        for left,right in itertools.product(group,repeat=2):
            sa,ua,na=left
            sb,ub,nb=right
            values={100*(Fraction(sa+i,na)-Fraction(sb+j,nb))
                    for i in range(ua+1) for j in range(ub+1)}
            low,high,v,tie=b.compare(left,right)
            self.assertEqual((min(values),max(values),0 in values),(low,high,tie))
            if v is not None:self.assertTrue(low<=v<=high)

    def test_cross_without_tie(self):
        lo,hi,v,tie=b.compare((1,1,3),(1,0,2))
        self.assertLess(lo,0)
        self.assertGreater(hi,0)
        self.assertEqual(v,0)
        self.assertFalse(tie)

    def test_unusable_pair(self):
        m,l=session([([3],[3,3]),([0],[2])])
        q,r,f=b.calculate(m,l)
        g=q["medians"]["strict"]
        self.assertEqual((g["low_pp"],g["high_pp"],g["valid_pairs"],g["valid_pp"]),(0,100,1,100))
        self.assertIsNone(r[0]["valid_pp"])

    def test_unknown_only(self):
        m,l=session([([3,3],[3])])
        q=b.calculate(m,l)[0]["medians"]["strict"]
        self.assertIsNone(q["valid_pp"])
        self.assertEqual((q["low_pp"],q["high_pp"]),(-100,100))

    def test_order_statistics(self):
        for sample in [[([0,3,3],[3,1]),([1,3],[2,0])],
                       [([0,3,3],[3,1]),([1,3],[2,0]),([3],[0,3,2])]]:
            m,l=session(sample)
            actual=b.calculate(m,l)[0]
            for cut,name in enumerate(("strict","usable")):
                values=[]
                for assignment in itertools.product([0,2],repeat=actual["unjudgeable"]):
                    stream=iter(assignment)
                    def rate(row):
                        return Fraction(sum((v if v!=3 else next(stream))<=cut for v in row),len(row))
                    values.append(median(100*(rate(a)-rate(d)) for a,d in sample))
                row=actual["medians"][name]
                self.assertAlmostEqual(row["low_pp"],float(min(values)))
                self.assertAlmostEqual(row["high_pp"],float(max(values)))

    def test_gaps(self):
        m,l=session([([1,3,2,2,0,1],[0,2,3])])
        m["records"][2]["breakBefore"]=True
        result=b.calculate(m,l)[2]
        got=[(x["min_frames"],x["max_frames"]) for x in result]
        self.assertEqual(got,[(2,2),(1,2),(2,2),(1,2)])
        m["records"][2]["breakBefore"]=False
        self.assertEqual(b.calculate(m,l)[2][0]["max_frames"],4)

    def test_input_rejection(self):
        for key,value in [("marks",{}),("session","other"),("finished",False)]:
            m,l=session([([0],[1])])
            l[key]=value
            with self.assertRaises(ValueError):b.calculate(m,l)
        for left in [(3,-1,2),(2,1,2),(0,0,0),(True,1,2)]:
            with self.assertRaises(ValueError):b.compare(left,(1,1,2))

    def test_demo_bytes_and_no_private_fields(self):
        private='PRIVATE_TEXT_123'
        m,l=session([([0,1,2],[3,1])])
        m["records"][0]["file"]=private
        m["warnings"]=[private]
        m["session"]=l["session"]=private
        report=b.calculate(m,l)
        self.assertNotIn(private,str(report))
        self.assertNotIn(private,b.render(*report))
        source=b.BASE/"af-lab/examples/blind"
        expected=b.BASE/"night-lab/examples/bounds"
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"case"
            args=source/"manifest.json",source/"labels.json",out
            b.export(*args)
            with self.assertRaises(FileExistsError):b.export(*args)
            for p in expected.iterdir():
                self.assertEqual(p.read_bytes(),(out/p.name).read_bytes(),p.name)
