from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import unittest

from afnight import eye_review as er
from afnight import eye_review_data as src

DECK = Path(__file__).resolve().parents[1]/"examples"/"eye-review"


def answer(*points, status=None):
    return dict(status=status or ("marked" if points else "none"),points=list(points))


def blank_doc(view,alias):
    meta,cards = view
    return dict(meta=deepcopy(meta),reviewer=alias,independent=True,
                answers=[dict(token=k,**answer()) for k in cards])


def item(key,group,stratum):
    parts = [dict(kind="bird")]
    if stratum=="box":
        parts.append(dict(kind="eye",box_xyxy=[10,20,12,22]))
    elif stratum=="point":
        parts.append(dict(kind="eye",point_xy=[10,20]))
    return dict(key=key,group=group,presence="present",items=parts)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.sets = er.pages(er.DEMO_SEED,True)
        self.docs = [blank_doc(view,alias) for view,alias in zip(self.sets,("oak","reed"))]

    def test_standalone_anonymous_examples(self):
        a,b = self.sets
        self.assertFalse(set(a[1]) & set(b[1]))
        self.assertNotEqual([r["key"] for r in a[1].values()], [r["key"] for r in b[1].values()])
        for name,(meta,cards) in zip(er.FILES,self.sets):
            html=er.render(meta,cards)
            self.assertEqual(html,(DECK/name).read_text(encoding="utf-8"))
            payload=json.loads(re.search(r'const deck=(.*?), \{meta,cards\}=deck',html)[1])
            self.assertEqual(set(payload),{"meta","cards"})
            self.assertTrue(all(set(c)=={"token","image"} and c["image"].startswith("data:image/svg+xml;base64,")
                                for c in payload["cards"]))
            for leak in ("demo-0","fb_","box_xyxy","point_xy","data:image/png",er.DEMO_SEED):
                self.assertNotIn(leak,html)
            self.assertIn("connect-src 'none'",html)

    def test_valid_pair_maps_distinct_orders(self):
        self.docs[0]["answers"][0].update(answer([10,20]))
        key=next(iter(self.sets[0][1].values()))["key"]
        a,b=er.paired(self.docs,self.sets)
        self.assertEqual(a[key]["points"],[[10,20]])
        self.assertEqual(b[key]["points"],[])
        self.assertEqual(set(a),set(b))

    def test_no_mix_of_reviewers_or_batches(self):
        for edit in (lambda d:d.update(reviewer="OAK"),lambda d:d.update(reviewer=""),
                     lambda d:d.update(independent=False),lambda d:d["meta"].update(practice=False),
                     lambda d:d["meta"].update(session="other"),lambda d:d["meta"].update(view="other"),
                     lambda d:d["meta"].update(fingerprint="other"),lambda d:d["answers"].reverse(),
                     lambda d:d["answers"].pop(),lambda d:d["answers"][0].update(status="pending"),
                     lambda d:d["answers"][0].update(token=d["answers"][1]["token"]),
                     lambda d:d["answers"][0].update(points=[[0,1]])):
            docs=deepcopy(self.docs)
            edit(docs[1])
            with self.assertRaises(ValueError):
                er.paired(docs,self.sets)
        with self.assertRaises(ValueError):
            er.paired(self.docs[::-1],self.sets)
        with self.assertRaises(ValueError):
            er.paired(self.docs[:1],self.sets)
        with self.assertRaises(ValueError):
            er.paired([self.docs[0],blank_doc(self.sets[0],"otter")],self.sets)

    def test_exclusive_boundaries_and_bad_points(self):
        er.validate_points([[0,0],[383.999,255.999]])
        for bad in ([[True,2]],[[float("nan"),2]],[[384,0]],[[0,256]],[[0,-.001]],
                    [[1,1],[1,1]],[[1,2,3]],[[j,1] for j in range(9)]):
            with self.assertRaises(ValueError):
                er.validate_points(bad)

    def test_single_zero_distance_and_inclusive_radius(self):
        ref=dict(key="k",group="g",stratum="point",original=[[0,0]],selected=[[0,0]])
        pairs=[(answer([0,0]),answer([0,0])),(answer([0,0]),answer([4,0])),
               (answer([0,0]),answer([4.001,0])),(answer([5,0]),answer([6,0])),
               (answer(),answer()),(answer(),answer([0,1])),(answer(),answer(status="uncertain")),
               (answer([0,0],[1,0]),answer([0,0]))]
        rows=[er.comparison(ref,a,b) for a,b in pairs]
        stats=er.summarize(rows)
        self.assertEqual(stats["statuses"],dict(agree=3,apart=1,both_none=1,multiple=1,uncertain=1,visibility_split=1))
        self.assertEqual(stats["zero_AB"],1)
        self.assertEqual(stats["original"],dict(eligible=3,not_comparable=0,both_hit=2,zero_A=2,zero_B=1,zero_both=1))
        self.assertEqual(stats["old_vs_selected"],dict(available=8,zero=8,agreed=3,both_hit=2))
        self.assertEqual(rows[-1]["matched_AB"],1)

    def test_missing_original_or_no_selected_does_not_become_a_miss(self):
        ref=dict(key="k",group="g",stratum="practice",original=[],selected=[])
        a=answer([1,1])
        summary,report=er.report([er.comparison(ref,a,a)],True)
        self.assertEqual(summary["all"]["original"]["not_comparable"],1)
        self.assertEqual(summary["all"]["selected"]["eligible"],0)
        self.assertIn("无分母",report)
        self.assertIn("合成练习",report)

    def test_group_exclusion_across_strata_and_deck(self):
        rows=[item("a","g1","box"),item("b","g1","point"),item("c","g2","point"),
              item("d","g3","unlabelled")]
        self.assertEqual({r["group"] for _,r in src.sample(rows,"seed",1)},{"g1","g2","g3"})
        rows[2]["group"]="g1"
        with self.assertRaises(ValueError):
            src.sample(rows,"seed",1)
        examples=src.drawings()
        examples[1]["group"]=examples[0]["group"]
        with self.assertRaises(ValueError):
            er.view(examples,"seed",0,True)

    def test_public_outputs_are_forbidden_for_private_decks(self):
        for path in (DECK,er.DEFAULT,er.PRIVATE/"outputs"/".."/"folder"):
            with self.assertRaises(ValueError):
                er.safe_folder(path)

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow 未安装")
    def test_reject_mismatched_pixels_and_groups(self):
        from PIL import Image
        image=Image.new("RGB",(384,256),(20,30,40))
        stream=io.BytesIO()
        image.save(stream,format="PNG")
        raw=stream.getvalue()
        png=hashlib.sha256(raw).hexdigest()
        sha=hashlib.sha256(b"".join(c.tobytes() for c in image.split())).hexdigest()
        row=dict(group="g",sha=sha)
        rec=dict(group="g",input_sha256=sha,png_sha256=png,historical_split="test")
        split=dict(split="test",png_sha256=png)
        self.assertTrue(src.check_png(raw,row,rec,split,True).startswith("data:image/png"))
        for bad in (dict(group="g2"),dict(input_sha256="0"*64),dict(png_sha256="0"*64)):
            with self.assertRaises(ValueError):
                src.check_png(raw,row,rec|bad,split,False)


if __name__=="__main__":
    unittest.main()
