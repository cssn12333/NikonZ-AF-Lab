"""三卡对齐核查的边界、揭盲顺序、静态网页和合成可复算示例。"""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from afnight import tri_field, tri_join as j, tri_session


class TestJoin(unittest.TestCase):
    def setUp(self):
        self.m, self.l, self.t = j.demo()

    def check(self):
        return j.join(self.m, self.l, self.t)

    def test_order_matrix_unknowns_and_missing_flags(self):
        report = self.check()
        self.assertEqual(report["runs"][0]["order_changes"], 2)
        self.assertEqual(report["matrix"], [[1,6,1,0], [1,2,1,0], [1,0,2,1], [0,0,1,1]])
        self.assertEqual(sum(map(sum, report["matrix"])), 18)
        a, b = report["frames"][:2]
        self.assertEqual((a["file"], a["tri_number"], a["mark"]), ("SYN_11.png", 2, 1))
        self.assertEqual((b["file"], b["tri_number"], b["mark"]), ("SYN_10.png", 1, 2))
        self.assertIsNone(report["frames"][10]["pairVerified"])
        self.assertIsNone(report["frames"][10]["breakBefore"])
        self.assertFalse(report["same_source_verified"])
        self.assertTrue(report["guard"]["legacy"])
        self.assertIn("顺序", j.render(report))

    def test_same_names_across_runs_and_metadata_are_distinct(self):
        self.m["records"][-1].update(metadataSource="RAW.NEF", pairVerified=False, breakBefore=True)
        # 两趟可以共享文件名，各自仍应匹配不同观测。
        self.m["records"][8]["file"] = "SYN_10.png"
        self.t["rows"][18]["file"] = "SYN_10.png"
        q = [r for r in self.check()["frames"] if r["file"] == "SYN_10.png"]
        self.assertEqual([(r["run"], r["display"]) for r in q], [("A01", "far"), ("B01", "center")])
        self.assertEqual((q[0]["pairVerified"], q[0]["breakBefore"]), (False, True))
        self.t["rows"][9]["file"] = "RAW.NEF"
        with self.assertRaisesRegex(ValueError, "A/B"):
            self.check()

    def test_different_type_group_mf_file_count_or_size(self):
        changes = [
            lambda m, t: t.pop("synthetic"),
            lambda m, t: t.update(synthetic=False),
            lambda m, t: t["rows"].pop(),
            lambda m, t: t["rows"][9].update(group="A02"),
            lambda m, t: t["rows"][9].update(file="syn_10.png"),
            lambda m, t: t["rows"][9].update(file="../SYN_10.png"),
            lambda m, t: t["rows"][3].update(file="other.jpg"),
            lambda m, t: t["rows"].pop(0),
            lambda m, t: t["rows"].append(dict(t["rows"][-1])),
            lambda m, t: m["records"][0].update(file=m["records"][1]["file"]),
            lambda m, t: t["rows"][9].update(file="SYN_11.nef"),
            lambda m, t: m["refs"].clear(),
            lambda m, t: m.update(size=[100, 100]),
        ]
        for i, change in enumerate(changes):
            with self.subTest(i=i):
                m, l, t = j.demo()
                change(m, t)
                with self.assertRaises(ValueError):
                    j.join(m, l, t)

    def test_malformed_or_changed_observations(self):
        changes = [
            lambda t: t.update(field_guard=None),
            lambda t: t.update(field_guard={"suppressed": "false"}),
            lambda t: t.pop("calibration"),
            lambda t: t["rows"][1].pop("flags"),
            lambda t: t["rows"][0]["cards"][0].update(flags=["noise"]),
            lambda t: t["rows"][0]["cards"][0].update(x=float("nan")),
            lambda t: t["rows"][12].pop("display"),
            lambda t: t["rows"][12].update(display="far"),
            lambda t: t["rows"][12].update(display="invalid"),
        ]
        for i, change in enumerate(changes):
            with self.subTest(i=i):
                m, l, t = j.demo()
                change(t)
                with self.assertRaises(ValueError):
                    j.join(m, l, t)

    def test_only_suppress_never_restore(self):
        self.t["rows"][12]["display"] = "unknown"
        self.assertEqual(self.check()["frames"][3]["display"], "unknown")
        self.t["rows"][2]["display"] = "unknown"
        self.assertTrue(self.check()["guard"]["suppressed"])
        self.assertTrue(all(r["display"] == "unknown" for r in self.check()["frames"]))

    def test_legacy_new_and_contradictory_references(self):
        for r in self.t["rows"]:
            if r["group"] in ("NEAR", "FAR"):
                for card in r["cards"]:
                    card["y"] += 120
        # 从原始观测复查，不能相信误留的展示值。
        self.assertTrue(self.check()["guard"]["suppressed"])
        self.t = tri_session.classify_all(self.t["rows"], synthetic=True)
        self.assertTrue(self.check()["guard"]["suppressed"])
        self.t = tri_field.protect(self.t)
        self.t["rows"][12]["display"] = "near"
        result = self.check()
        self.assertFalse(result["guard"]["legacy"])
        self.assertTrue(result["guard"]["suppressed"])
        self.assertTrue(all(r["display"] == "unknown" for r in result["frames"]))
        self.assertEqual([row[-1] for row in result["matrix"]], [8,4,4,2])
        self.t["field_guard"]["suppressed"] = False
        with self.assertRaises(ValueError):
            self.check()

    def test_healthy_current_report_is_not_legacy(self):
        self.t = tri_field.protect(self.t)
        self.m["demo"] = self.t["synthetic"] = False
        self.m["size"] = [6048, 4032]
        result = self.check()
        self.assertFalse(result["guard"]["suppressed"] or result["guard"]["legacy"])
        self.assertFalse(result["synthetic"])
        self.assertIn("尚未验证同一原片", j.render(result))

    def test_no_injected_markup_or_camera_fields(self):
        self.m["warnings"].append("</p><script>alert(1)</script>")
        self.m["records"][0]["meta"] = {"private": "敏感信息"}
        report = self.check()
        html = j.render(report)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("敏感信息", str(report))
        self.assertIn("default-src 'none'", html)


class TestFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.demo = self.folder / "合成"
        self.dest = self.folder / "联读"
        j.export_demo(self.demo)
        self.inputs = [self.demo / "manifest.json", self.demo / "labels.json", j.EXAMPLE]

    def test_example_and_repeated_reproduction(self):
        page = j.export(*self.inputs, self.dest)
        for name in ("report.json", "index.html"):
            expected = self.demo / name
            self.assertEqual(expected.read_bytes(), page.with_name(name).read_bytes())
            self.assertEqual(expected.read_bytes(), (j.EXAMPLE.parent.parent / "tri-join" / name).read_bytes())
        with self.assertRaises(FileExistsError):
            j.export(*self.inputs, self.dest)
        with patch.object(j, "ROOT", self.folder), self.assertRaises(ValueError):
            j.export(*self.inputs, self.folder / "night-lab/private")

    def test_must_finish_before_reading_third_file(self):
        _, labels, _ = j.demo()
        for change in (dict(finished=False), dict(session="wrong"), dict(marks={})):
            with self.subTest(change=change):
                self.inputs[1].write_bytes(j._encode({**labels, **change}))
                choose = MagicMock()
                with self.assertRaises(ValueError):
                    j.export(*self.inputs[:2], choose, self.dest)
                choose.assert_not_called()
                self.assertFalse(self.dest.exists())

    def test_no_partial_export_if_contradiction_or_duplicate_keys(self):
        m, _, _ = j.demo()
        m["records"][0]["file"] = "other.jpg"
        self.inputs[0].write_bytes(j._encode(m))
        with self.assertRaises(ValueError):
            j.export(*self.inputs, self.dest)
        self.assertFalse(self.dest.exists())
        self.inputs[0].write_text('{"schema":1,"schema":1}', encoding="utf8")
        with self.assertRaisesRegex(ValueError, "重复键"):
            j.export(*self.inputs, self.dest)

    def test_gui_and_cancel(self):
        tk = MagicMock()
        ask = tk.filedialog.askopenfilename
        with patch.dict(sys.modules, {"tkinter": tk}), patch.object(j.webbrowser, "open") as show, \
                redirect_stdout(StringIO()):
            args = ["--out", str(self.dest)]
            ask.side_effect = [*map(str, self.inputs[:2]), ""]
            j.main(args)
            show.assert_not_called()
            self.assertFalse(self.dest.exists())
            ask.side_effect = list(map(str, self.inputs))
            j.main(args)
            show.assert_called_once_with((self.dest / "index.html").resolve().as_uri())
        self.assertEqual(ask.call_count, 6)
        tk.messagebox.showerror.assert_not_called()


if __name__ == "__main__":
    unittest.main()
