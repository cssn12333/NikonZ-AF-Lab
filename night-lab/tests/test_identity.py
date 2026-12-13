"""Scope, prefix identity, input contracts, and cross-checks of the locked artifacts."""

import csv
from dataclasses import asdict, replace
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from afnight import identity as study
from afnight import identity_model as m
from afnight import identity_latch as latch
from afnight import identity_replay as replay

PLAN = study.load_protocol()
HERE = study.HERE
GATE = m.Gate(**json.loads((HERE/"frozen.json").read_text(encoding="utf-8"))["choice"])


def sample(scene):
    return m.world(PLAN,"train",scene,15103)


class CausalTest(unittest.TestCase):
    def test_each_plan_reads_one_frame_only(self):
        w = sample("fast_near")
        seen = []
        def tape():
            for obs in w.samples:
                seen.append(obs)
                yield obs
        for step in m.experts(tape()):
            self.assertEqual(seen[-1][0], step.sample_ms)
            self.assertEqual(step.ready_ms,step.sample_ms+20)
            self.assertEqual(step.arrival_ms,step.sample_ms+30)

    def test_unchanged_range_baseline(self):
        w = sample("slow_far")
        source = m.prior.trace(w.samples,m.CFG,m.prior.Rule("r",12,2.4,60))
        actual = m.trace({s.arrival_ms:s.choices[1] for s in m.experts(w.samples)})
        self.assertEqual(source,actual)

    def test_no_future_packet(self):
        step = m.Step(200,220,230,180,(.3,.31,.32))
        cue = m.Cue(199,221,.8,.05,.05,.5,.97)
        with self.assertRaises(ValueError):
            m.Observer(GATE,"fusion").choose(step,[cue])
        same = replace(cue,ready_ms=220)
        self.assertEqual(m.Observer(GATE,"fusion").choose(step,[same])[0],2)
        self.assertEqual(m.Observer(GATE,"fusion").choose(step,[replace(same,captured_ms=160)])[0],1)

    def test_later_cue_does_not_change_prefix(self):
        w = sample("return_far")
        cues = m.packets(PLAN,w,.97,40)[0]
        early = tuple(c for c in cues if c.ready_ms<=1100)
        for fixed in (True,False):
            for mode in ("box","video","request","fusion"):
                a,b = (replay.replay(w.samples,t,mode,fixed) for t in (cues,early))
                self.assertEqual([r for r in a if r["ready_ms"]<=1100],
                                 [r for r in b if r["ready_ms"]<=1100])

    def test_fast_slow_indistinguishable_to_video(self):
        a,b = sample("fast_far"),sample("slow_far")
        x,y = (m.packets(PLAN,w,.90,40)[0] for w in (a,b))
        self.assertEqual(a.samples,b.samples)
        self.assertNotEqual(a.truth,b.truth)
        self.assertEqual([study.projected(c,"video") for c in x],
                         [study.projected(c,"video") for c in y])
        self.assertGreater(study.first_divergence(a,b,x,y,"video"),2000)
        for fixed in (True,False):
            self.assertEqual(replay.replay(a.samples,x,"video",fixed),
                             replay.replay(b.samples,y,"video",fixed))

    def test_identical_return_switch_prefix(self):
        a,b = sample("return_near"),sample("fast_near")
        x,y = (m.packets(PLAN,w,.90,40)[0] for w in (a,b))
        limit = a.event+a.duration
        self.assertEqual([r for r in a.samples if r[0]<limit],[r for r in b.samples if r[0]<limit])
        self.assertGreaterEqual(study.first_divergence(a,b,x,y,"video"),limit+10)
        self.assertLess(study.first_divergence(a,b,x,y,"fusion"),limit+10)

    def test_placebo_timing_and_common_noise(self):
        a,b = sample("object_near"),sample("fast_near")
        true,placebo,scrambled = m.packets(PLAN,a,.90,40)
        self.assertEqual(placebo,m.packets(PLAN,b,.90,40)[1])
        for real,null,fake in zip(true,placebo,scrambled):
            self.assertEqual(real.ready_ms,null.ready_ms)
            self.assertEqual(real.confidence,null.confidence)
            self.assertEqual(study.projected(real,"video"),study.projected(fake,"video"))

    def test_neutral_weak_evidence_abstains(self):
        w = sample("fast_near")
        cues = m.packets(PLAN,w,.65,40)[0]
        for mode in ("video","fusion","box","request"):
            self.assertTrue(all(i==1 for _,i,_ in m.decisions(m.experts(w.samples),cues,GATE,mode)))

    def test_latched_expert_cannot_reopen_after_commit(self):
        w = sample("slow_far")
        cues = m.packets(PLAN,w,.97,40)[0]
        epoch,committed = None,None
        for step,i,_ in latch.latched(w.samples,m.experts(w.samples),cues,GATE,"fusion"):
            if epoch!=step.jump_ms:
                epoch,committed = step.jump_ms,None
            if epoch is not None and step.sample_ms-epoch<=500:
                if committed is not None:
                    self.assertEqual(i,committed)
                if i!=2:
                    committed = i

    def test_observable_schema_and_missing_rows(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"data.csv"
            for text in ("sample_ms,q,truth\n0,.35,.37\n", "sample_ms,q\n20,.3\n60,.4\n",
                         "sample_ms,q\n0,nan\n", "sample_ms,q\n0,\n"):
                path.write_text(text,encoding="utf-8")
                with self.assertRaises(ValueError):
                    replay.load_range(path)
            path.write_text("sample_ms,q\n20,.3\n40,\n",encoding="utf-8")
            self.assertEqual(replay.load_range(path),[(20,.3),(40,None)])
            head = ",".join(replay.CUE)+"\n"
            path.write_text(head+"10,40,0.2,,,,0.9\n",encoding="utf-8")
            self.assertIsNone(replay.load_cues(path)[0].same)
            for line in ["20,15,.3,,,,.8","20,25,.3,,,,inf","20,25,.3,0.4,,2,.8"]:
                path.write_text(head+line+"\n",encoding="utf-8")
                with self.assertRaises(ValueError):
                    replay.load_cues(path)


class ArtifactTest(unittest.TestCase):
    def test_split_separation(self):
        cases = [set(PLAN[s]["seeds"]) for s in ("train","test","stress")]
        diag = json.loads((HERE/"latch.json").read_text(encoding="utf-8"))
        cases.extend(set(diag[s]) for s in ("test_seeds","stress_seeds"))
        cases.append(set(json.loads((HERE/"ablation.json").read_text(encoding="utf-8"))["seeds"]))
        self.assertEqual(len(set.union(*cases)),sum(map(len,cases)))

    def test_frozen(self):
        lock = json.loads((HERE/"frozen.json").read_text(encoding="utf-8"))
        for k,path in (("runner",study.__file__),("observer",m.__file__),
                       ("train",HERE/"train.csv"),("protocol",HERE/"protocol.json")):
            self.assertEqual(study.old.fingerprint(path),lock[k])
        lock = json.loads((HERE/"latch_frozen.json").read_text(encoding="utf-8"))
        self.assertEqual(study.old.fingerprint(latch.__file__),lock["runner"])

    def test_replay_contract(self):
        root = HERE/"replay"
        samples,cues = replay.load_range(root/"range.csv"),replay.load_cues(root/"cues.csv")
        with TemporaryDirectory() as tmp:
            result = Path(tmp)/"result.csv"
            study.old.write_csv(result,replay.replay(samples,cues,"fusion"))
            self.assertEqual(result.read_text(encoding="utf-8"),(root/"commands.csv").read_text(encoding="utf-8"))

    def test_masks_match_every_cell(self):
        totals = {}
        def key(row):
            return (row["split"],row["p"],row["lag_ms"],row["scene"])
        with gzip.open(HERE/"windows.csv.gz","rt",encoding="utf-8",newline="") as f:
            for r in csv.DictReader(f):
                ref = study.Result(int(r["baseline"]),0,0)
                for mode in PLAN["policies"]:
                    obs = study.Result(int(r[mode]),int(r[mode+"_wrong"]),int(r[mode+"_post"]))
                    self.assertFalse(obs.mask&obs.other_mask)
                    totals.setdefault((key(r),mode),study.Count()).add(obs,ref)
        with (HERE/"summary.csv").open(encoding="utf-8",newline="") as f:
            for r in csv.DictReader(f):
                result = totals.pop((key(r),r["policy"]))
                for k,v in asdict(result).items():
                    self.assertEqual(v,int(r[k]))
        self.assertFalse(totals)

    def test_inseparable_prefix_floor(self):
        with (HERE/"bounds.csv").open(encoding="utf-8",newline="") as f:
            for r in csv.DictReader(f):
                self.assertGreaterEqual(int(r["misses"]),int(r["forced"]))
                if r["pair"]=="fast-slow" and r["policy"]=="video":
                    self.assertGreater(int(r["forced"]),0)


if __name__=="__main__":
    unittest.main()
