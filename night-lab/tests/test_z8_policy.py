import csv
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if importlib.util.find_spec("numpy") is None:
    raise unittest.SkipTest("复核需要 NumPy")

from afnight import z8_policy as p, z8_policy_checks as check

RAW=Path(__file__).resolve().parents[2]/"private/data/z8"
HAS_RAW=all((RAW/name).is_file() for name in p.d.PINS)
HAS_SCIPY=importlib.util.find_spec("scipy") is not None


def row(i,value,burst="B06",**changes):
    record=dict(burst_id=burst,group_id="L"+burst[1:],frame_in_burst=str(i),
                shutter_count=str(i+120),epoch_s=str(i*.05),af_seq=str(i),
                frame_phase="STEADY_VALID",focus_result="1",dma_fallback_flag="0",
                has_e7at="3",hw_lens_enc=str(100+10*i),hw_lens_enc_clean=str(100+10*i),
                box_tenengrad=str(value),pdaf_final_def="-2",pdaf_rel_span="1",
                pdaf_contrast_span="4",lens_pos_at_drive="80",drive_age_ms="34",drive_target_pos="")
    return {**dict.fromkeys(p.d.MATCH,"1"),**record,**changes}


def alarm(t,value,burst="B06"):
    return dict(t=t,burst=burst,**dict.fromkeys(p.FLAGS,value))


class TestDecisions(unittest.TestCase):
    def test_onset_refractory_gap_and_late_control(self):
        signals=[alarm(t,value) for t,value in zip((0,1,2,3,4,8),(1,1,0,1,1,1))]+[alarm(0,1,"B07")]
        masks=p.decisions(signals)
        self.assertEqual(masks["phase_onset"].tolist(),[1,0,0,1,0,1,1])
        self.assertEqual(masks["phase_first_burst"].tolist(),[1,0,0,0,0,0,1])
        self.assertEqual(masks["late"].tolist(),[0,1,0,0,1,0,0])
        for length in range(1,len(signals)+1):
            for policy,values in p.decisions(signals[:length]).items():
                self.assertEqual(values.tolist(),masks[policy][:length].tolist())

    def test_no_future_inputs_or_clock(self):
        rows=[row(i,v) for i,v in enumerate([90,100,60,20,90])]
        before=list(p.prefix_rows(rows))
        changed=rows[:3]+[row(3,500,hw_lens_enc="0",pdaf_final_def="-200",af_x="50"),row(4,4)]
        self.assertEqual(before[:3],list(p.prefix_rows(changed))[:3])
        self.assertEqual(before[:3],list(p.prefix_rows(rows[:3])))
        self.assertNotEqual(p.labels(rows,2),p.labels(changed,2))
        self.assertEqual([r["up10"] for r in before],[0,1,1,1,1])

    @unittest.skipUnless(HAS_SCIPY,"模型重拟合需要 SciPy")
    def test_entire_held_group_labels_excluded_from_its_fit(self):
        def predict(future):
            prefix=[]; edges=[]
            for burst in ("B06","B07","B08"):
                sample=[row(i,v,burst) for i,v in enumerate((80,20,90,10,100,10,11,90))]
                if burst=="B06":
                    sample[5]=row(5,future,burst)
                prefix+=list(p.prefix_rows(sample))
                edges+=p.d.samples(sample)[0]
            return [r for r in p.forecast(prefix,edges,"group") if r["burst"]=="B06" and r["t"]<5]
        self.assertEqual(predict(1),predict(500))

    def test_never_bridge_missing_observation(self):
        rows=[row(0,100),row(1,0,hw_lens_enc="",has_e7at="0"),row(2,10)]
        a,b=list(p.prefix_rows(rows))
        self.assertEqual((a["t"],b["t"],b["up10"]),(0,2,0))
        self.assertIsNone(p.labels(rows,0)["drop"])
        self.assertIsNone(p.labels(rows,2)["drop"])

    def test_exact_recovery_boundary_and_loss(self):
        rows=[row(0,100),row(1,50),row(2,80,hw_lens_enc="105")]
        out=p.labels(rows,0)
        self.assertEqual((out["valley"],out["up"],out["returned"]),(1,1,1))
        rows[2].update(box_tenengrad="79.99",hw_lens_enc="106")
        out=p.labels(rows,0)
        self.assertEqual((out["valley"],out["returned"]),(0,0))
        rows[1]["box_tenengrad"]="100"
        out=p.labels(rows,0)
        self.assertEqual((out["peak"],out["ge"]),(0,1))
        self.assertEqual(p.labels(rows,1)["pair"],1)
        self.assertIsNone(p.labels(rows,1)["peak"])
        self.assertEqual(check.compare(100,125,99,25),(False,True))
        self.assertEqual(check.compare(100,80,102,25),(True,False))

    def test_replay_exactly_matches_published_files(self):
        frozen=json.loads((p.BUNDLE/"frozen.json").read_text("utf8"))
        for name,digest in frozen["sha256_lf"].items():
            self.assertEqual(p.digest(p.BUNDLE.parents[1]/name),digest)
        records=p.signals(p.BUNDLE/"signals.csv")
        self.assertEqual(len(records),1291+626)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/"results"
            result=p.evaluate(records,folder)
            self.assertFalse(result["all_pass"])
            self.assertEqual(sum(result["gates"].values()),2)
            for name,digest in frozen["results"].items():
                self.assertEqual(p.digest(folder/name),digest)
            with self.assertRaises(FileExistsError):
                p.evaluate(records,folder)

    @unittest.skipUnless(HAS_RAW and HAS_SCIPY,"模型复算需要三份原表和 SciPy")
    def test_raw_data_regenerate_every_signal(self):
        self.assertEqual(p.rebuild(RAW),p.signals(p.BUNDLE/"signals.csv"))

    @unittest.skipUnless(HAS_RAW,"事后对称阈值需要原表")
    def test_independent_endpoints(self):
        with (p.BUNDLE/"sensitivity.csv").open(encoding="utf8",newline="") as f:
            self.assertEqual(list(csv.DictReader(f)),[{k:str(v) for k,v in r.items()} for r in check.check(RAW)])


if __name__=="__main__":
    unittest.main()

