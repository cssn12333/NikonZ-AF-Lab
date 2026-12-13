"""A separate brute-force oracle for the visible-frame sensitivity table."""
from itertools import product
from fractions import Fraction
from pathlib import Path
import json,random,shutil,subprocess,unittest
HERE=Path(__file__).resolve().parents[1]/'examples/sync'


def brute(timeline,photos):
    pool=[];grouped={};unknown=[]
    for i,s in enumerate(timeline):
        if not s:continue
        grouped[i]=list(range(len(pool),len(pool)+len(s)))
        for c in s:
            if c=="U":unknown.append(len(pool))
            pool.append(c)
    allrows={}
    wide=set()
    for binary in product("GR",repeat=len(unknown)):
        for index,v in zip(unknown,binary):pool[index]=v
        included=[];optional=[]
        for j,(i,label) in enumerate(photos):
            if not all(k in grouped for k in (i-1,i,i+1)):
                optional.append((j,label));continue
            window=grouped[i-1][-1:]+grouped[i]+grouped[i+1][:1]
            if all(pool[k]=="G" for k in window):included.append((j,label))
        # Enumerate all unknown photo labels independently, no use of DP bounds.
        def count(selected):
            for bits in product([0,1],repeat=sum(v=="U" for _,v in selected)):
                yield (len(selected),sum(v=="B" for _,v in selected)+sum(bits))
        for n,h in count(included):allrows.setdefault(n,set()).add(h)
        for mask in product([0,1],repeat=len(optional)):
            wide.update(count(included+[x for y,x in zip(mask,optional) if y]))
    return [[n,min(v),max(v)] for n,v in sorted(allrows.items())],wide


def evaluate(cases):
    program=r"""
    const b=require('./board.js'), o=require('./overlap.js');
    const n=i=>b.number("77",i),fs=require("node:fs");
    const cases=JSON.parse(fs.readFileSync(0,"utf8"));
    const results=cases.map(([states,labels,flag])=>{
        let phone=states.map((s,i)=>s?n(i)+" "+s:"").filter(Boolean).join("\n");
        let photos=labels.map(([i,l],j)=>"P"+j+" "+(i<0?"?":n(i))+" "+l).join("\n");
        return o.solve(phone,photos,flag);
    });
    console.log(JSON.stringify(results));
    """
    r=subprocess.run(["node","-e",program],cwd=HERE,input=json.dumps(cases),capture_output=True,text=True,encoding="utf8")
    if r.returncode:raise ValueError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"),"Node needed to run the original offline script")
class TestSharedFrames(unittest.TestCase):
    def check_cases(self,cases):
        actual=evaluate(cases)
        self.assertEqual(len(cases),len(actual))
        for case,row in zip(cases,actual,strict=True):
            expected,allpairs=brute(*case[:2])
            self.assertEqual(row["rows"],expected,case)
            for name,pairs in [("core",[(n,k) for n,a,b in expected for k in (a,b)]),("wide",allpairs)]:
                val=row[name]
                self.assertEqual(val["empty"],any(n==0 for n,_ in pairs),case)
                rates={Fraction(k,n) for n,k in pairs if n}
                if rates:
                    self.assertEqual(min(rates),Fraction(*val["lo"]),case)
                    self.assertEqual(max(rates),Fraction(*val["hi"]),case)
                else:self.assertIsNone(val["lo"]);self.assertIsNone(val["hi"])

    def test_shared_negative_control(self):
        x=[list("GGUGGGGGGRG"),[(1,"S"),(2,"B"),(5,"S"),(6,"B"),(9,"B"),(-1,"U")],True]
        row=evaluate([x])[0]
        self.assertEqual(row["rows"],[[2,1,1],[4,2,2]])
        self.assertEqual(row["wide"],{"lo":[1,3],"hi":[2,3],"empty":False})
        self.assertIsNone(evaluate([[x[0],x[1],False]])[0])
        self.check_cases([x])

    def test_all_patterns(self):
        self.check_cases([[s,[(1,"S"),(2,"B"),(3,"U")],True] for s in product("GRU",repeat=5)])

    def test_random_multi_frame_and_gaps(self):
        r=random.Random(6609);cases=[]
        while len(cases)<400:
            s=[r.choice(["", "G","R","U","UG","GU","RU","GUU","UUG","UUU","GUG","GRUG","UUGU","GG"]) for _ in range(r.randint(3,10))]
            if sum(a.count("U") for a in s)>7:continue
            p=[(r.randint(-1,len(s)),r.choice("SBU")) for _ in range(r.randint(1,6))]
            cases.append([s,p,True])
        self.check_cases(cases)

    def test_long_segment(self):
        t=["UGUGU"]*998+["G"]*2
        photos=[(i,"S" if i%2 else "B") for i in range(1,999)]
        x=evaluate([[t,photos,True]])[0]
        self.assertEqual(x["complete"],998)
        self.assertEqual(len(x["rows"]),999)
        self.assertEqual(x["rows"][-1],[998,499,499])
        self.assertTrue(x["core"]["empty"])


if __name__=="__main__":unittest.main()
