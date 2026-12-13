import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from afnight import preflight as p
from afnight.burst56 import Descriptor


class TestPreflight(unittest.TestCase):
    def setUp(self):
        self.data=p.demo_groups()
        self.group=self.data["A01"]
        self.first=self.group[0][1]

    def test_repair_and_order(self):
        g=p.parse_run("A01",list(reversed(self.group)))
        self.assertEqual([r["number"] for r in g["rows"]],[1,2,3,4])
        self.assertEqual(g["source"],{"low_byte":4})
        self.assertEqual(g["nominal_fps"],7.143)
        self.assertNotIn("error",g["notes"])

    def test_skip_is_not_a_slow_frame_rate(self):
        g=p.parse_run("B01",self.data["B01"])
        self.assertIsNone(g["nominal_fps"])
        self.assertTrue(g["rows"][-1]["gap"])
        self.assertTrue(g["rows"][-1]["blind_break"])
        self.assertIn("error",g["notes"])

    def test_missing_count_does_not_hide_other_counter_conflict(self):
        items=self.group[:3]
        del items[1][1]["ShutterCount"]
        good=p.parse_run("A01",items)
        self.assertEqual(good["nominal_fps"],7.143)
        items[2][1]["ShutterCount"]+=1
        g=p.parse_run("A01",items)
        self.assertIn("增量不符",str(g["notes"]["error"]))
        self.assertIsNone(g["nominal_fps"])
        # A conflict between endpoints does not identify an adjacent break.
        self.assertFalse(any(r["gap"] or r["blind_break"] for r in g["rows"]))

    def test_missing_block_does_not_mask_duplicate_ordinal(self):
        g=p.parse_run("B04",self.data["B04"])
        self.assertEqual([r["number"] for r in g["rows"]],[1,None,1])
        self.assertIn("帧号重复",str(g["notes"]["error"]))
        self.assertIsNone(g["nominal_fps"])
        # Different start IDs may legitimately reuse an ordinal.
        mixed=p.parse_run("A01",[self.group[0],self.data["B02"][0]])
        self.assertNotIn("帧号重复",str(mixed["notes"]))
        self.assertNotIn("增量不符",str(mixed["notes"]))

    def test_wrap_has_two_orders_and_does_not_change_preflight_clock(self):
        items=sorted(self.data["A03"])
        g=p.parse_run("A03",items)
        self.assertEqual((g["order"],g["blind_order"]),("连拍帧号","自然文件名"))
        self.assertEqual([r["blind_frame"] for r in g["rows"]],[4,1,2,3])
        self.assertEqual(g["nominal_fps"],7.143)
        self.assertIn("回卷",str(g["notes"]["warn"]))
        for i,(_,meta,_) in enumerate(self.data["A03"]):
            meta["ShutterCount"]=1000+i
        g=p.parse_run("A03",items)
        self.assertEqual(g["blind_order"],"快门编号")
        self.assertEqual([r["blind_frame"] for r in g["rows"]],[1,2,3,4])
        self.assertNotIn("回卷",str(g["notes"]))

    def test_ordinal_gap_not_used_in_blind_streak(self):
        g=p.parse_run("B03",self.data["B03"])
        self.assertIsNone(g["nominal_fps"])
        self.assertEqual([r["gap"] for r in g["rows"]],[False,False,True])
        self.assertFalse(any(r["blind_break"] for r in g["rows"]))
        self.assertIn("盲评跨过",str(g["notes"]["warn"]))
        # With a missing first count the other two still form a countable break.
        items=self.data["B01"]
        del items[0][1]["ShutterCount"]
        g=p.parse_run("B01",items)
        self.assertEqual(g["blind_order"],"自然文件名")
        self.assertTrue(g["rows"][-1]["blind_break"])
        self.assertNotIn("盲评跨过",str(g["notes"]))

    def test_natural_sort_uses_stem_digits_and_preserves_input_ties(self):
        items=[(f"X_{i}.JPG",r[1],None) for i,r in zip(("10","2","01","1"),self.data["A03"])]
        g=p.parse_run("A03",items[::-1])
        self.assertEqual([r["blind_frame"] for r in g["rows"]],[4,3,2,1])
        self.assertIn("同位",str(g["notes"]["warn"]))

    def test_first_missing(self):
        g=p.parse_run("A02",self.data["A02"])
        self.assertIn("首个",str(g["notes"]))
        self.assertFalse(any(r["gap"] for r in g["rows"]))

    def test_two_bursts(self):
        g=p.parse_run("A01",self.group+self.data["B02"])
        self.assertEqual(g["keys"],2)
        self.assertIn("error",g["notes"])
        self.assertIsNone(g["nominal_fps"])

    def test_subsecond_resolution_and_timezone(self):
        a={"SubSecDateTimeOriginal":"2001:01:01 23:59:59.98+08:00","Model":"M"}
        b={"SubSecDateTimeOriginal":"2001:01:02 00:00:00.000+08:00","Model":"M"}
        self.assertEqual(p.clock(b)[0]-p.clock(a)[0],20_000_000)
        self.assertFalse(p.pair(a,b)[0])
        self.assertTrue(p.pair(a,a)[0])
        for s in ["2001:01:01 01:00:00","2001:02:30 01:00:00.12","junk"]:
            self.assertIsNone(p.clock({"SubSecDateTimeOriginal":s}))
        self.first["SubSecDateTimeOriginal"]+="+03:00"
        self.assertIsNone(p.parse_run("A01",self.group)["nominal_fps"])

    def test_names_no_shutter_and_time_ties(self):
        for f,meta,_ in self.group:
            meta.pop("ShutterCount")
        g=p.parse_run("A01",list(reversed(self.group)))
        self.assertEqual(g["order"],"连拍帧号")
        self.first["SubSecDateTimeOriginal"]=self.group[1][1]["SubSecDateTimeOriginal"]
        self.assertIsNone(p.parse_run("A01",self.group)["nominal_fps"])

    def test_mismatch_does_not_attach_other_metadata(self):
        other={**self.first,"ShutterCount":200}
        g=p.parse_run("A01",[("same.jpg",self.first,other)])
        self.assertEqual(g["keys"],0)
        self.assertEqual(g["rows"][0]["pair"],"conflict")
        self.assertIsNone(g["blind_order"])
        self.assertIsNone(g["rows"][0]["blind_frame"])
        self.assertIsNone(g["rows"][0]["blind_break"])
        self.assertFalse(p.pair(self.first,{})[0])
        self.assertFalse(p.pair(self.first,{**self.first,"FocusMode":"AF-S"})[0])

    def test_unknown_and_untrusted(self):
        for val in ["base64:!!!","base64:","",None]:
            self.assertEqual(p.descriptor({**self.first,"MakerNotes0x56":val})[1],"unknown")
        self.assertEqual(p.descriptor({**self.first,"Model":"unknown"})[1],"unknown")
        self.assertEqual(p.descriptor({**self.first,"BurstShotNumber":1})[1],"conflict")
        desc=Descriptor(1,100,112,2,1)
        b="base64:"+base64.b64encode(desc.block()).decode("ascii")
        self.assertEqual(p.descriptor({**self.first,"MakerNotes0x56":b})[1],"conflict")

    def test_duplicates_and_changes(self):
        self.data["B01"]=self.group
        self.data["B02"][1][1]["ISO"]=1250
        report=p.evaluate(self.data)
        self.assertTrue(any("共享连拍标识" in w for w in report["warnings"]))
        self.assertTrue(any("共享快门编号" in w for w in report["warnings"]))
        self.assertTrue(any("ISO" in w for w in report["warnings"]))

    def test_report_scope(self):
        self.group[0]=("<script>bad()</script>",self.first,None)
        out=p.evaluate(self.data,demo=True)
        for key in ["SubSecDateTimeOriginal","MakerNotes0x56","ShutterCount","base64:"]:
            self.assertNotIn(key,json.dumps(out))
        with TemporaryDirectory() as d:
            dest=Path(d)/"report"
            page=p.write(out,dest).read_text("utf-8")
            self.assertNotIn("<script>",page)
            self.assertIn("合成",page)
            for txt in ("回卷","预计盲评序","预计盲评断点","不引用","改名不能补断点","breakBefore","保留原件"):
                self.assertIn(txt,page)
            with self.assertRaises(FileExistsError):
                p.write(out,dest)

    def test_no_empty_or_missing_groups(self):
        with self.assertRaises(ValueError):
            p.parse_run("B01",[])
        self.data.pop("A01")
        with self.assertRaises(ValueError):
            p.evaluate(self.data)
