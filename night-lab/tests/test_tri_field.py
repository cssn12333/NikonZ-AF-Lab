"""三卡实拍保护。示例数据与接口反例均不代表实拍。"""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from afnight import tri_field, tri_session

DEMO = Path(__file__).resolve().parents[1] / "examples/tri-demo/readings.json"


def observations():
    return json.loads(DEMO.read_text("utf8"))["rows"]


def displaced():
    rows = observations()
    for row in rows:
        if row["group"] in ("NEAR", "FAR"):
            for card in row["cards"]:
                card["y"] += 120
    return tri_session.classify_all(rows)


def embedded(html):
    return json.loads(html.split('<script id="data" type="application/json">')[1].split("</script>")[0])


class ReferenceChecks(unittest.TestCase):
    def test_observed_boundary_and_preserved_diagnostics(self):
        source = displaced()
        self.assertFalse(source["warnings"])
        self.assertTrue(source["calibration"])
        self.assertEqual(sum(r["display"] != "unknown" for r in source["rows"]
                             if r["group"] in ("A01", "B01")), 16)
        before = json.dumps(source)
        checked = tri_field.protect(source)
        self.assertEqual(before, json.dumps(source))
        self.assertEqual([q["reason"] for q in checked["field_guard"]["issues"]], ["placement"] * 6)
        self.assertTrue(all(r["display"] == "unknown" for r in checked["rows"]))
        self.assertEqual(checked["rows"], [{**r, "display": "unknown"} for r in source["rows"]])

    def test_individual_reference_rejections(self):
        for group in ("NEAR", "MF", "FAR"):
            for prop, factor, reason in (("side", 1.12, "size"), ("x", 1.5, "placement"),
                                         ("contrast", .4, "contrast"), ("score", .1, "energy")):
                with self.subTest(group=group, prop=prop):
                    rows = observations()
                    ref = next(r for r in rows if r["group"] == group)
                    for card in ref["cards"]:
                        card[prop] *= factor
                    report = tri_field.protect(tri_session.classify_all(rows))
                    guard = report["field_guard"]
                    self.assertTrue(guard["suppressed"] and guard["calibrated"])
                    self.assertEqual([(q["file"], q["reason"]) for q in guard["issues"]],
                                     [(ref["file"], reason)])

    def test_quality_flags_do_not_implicate_other_references(self):
        for flag in ("clipping_risk", "low_contrast", "noise", "weak_frame",
                     "weak_texture", "weak_match", "undersampled", "future_warning"):
            with self.subTest(flag=flag):
                rows = observations()
                rows[0]["flags"] = [flag]
                source = tri_session.classify_all(rows, synthetic=True)
                checked = tri_field.protect(source)
                self.assertTrue(checked["field_guard"]["suppressed"])
                self.assertEqual([q["flags"] for q in checked["field_guard"]["issues"]], [[flag]])

    def test_unlocalized_extra_even_if_calibration_exists(self):
        rows = observations()
        rows.append(dict(group="FAR", file="extra.jpg", flags=[], cards=None, error="无法定位"))
        checked = tri_field.protect(tri_session.classify_all(rows))
        self.assertTrue(checked["calibration"])
        issue, = checked["field_guard"]["issues"]
        self.assertEqual((issue["group"], issue["reason"], issue["error"]),
                         ("FAR", "localization", "无法定位"))
        self.assertTrue(all(r["display"] == "unknown" for r in checked["rows"]))

    def test_no_calibration_is_not_nine_individual_defects(self):
        rows = observations()
        for r in rows:
            if r["group"] == "MF":
                r["cards"] = rows[0]["cards"]
        checked = tri_field.protect(tri_session.classify_all(rows))
        guard = checked["field_guard"]
        self.assertTrue(guard["suppressed"])
        self.assertFalse(guard["calibrated"])
        self.assertEqual(guard["issues"], [])
        self.assertIn("无法建立", checked["warnings"][0])

    def test_bad_query_alone_does_not_suppress_others(self):
        rows = observations()
        rows[9]["flags"] = ["noise"]
        rows[10]["cards"] = None
        source = tri_session.classify_all(rows)
        checked = tri_field.protect(source)
        self.assertFalse(checked["field_guard"]["suppressed"])
        self.assertEqual(checked["rows"], source["rows"])
        self.assertEqual([r["display"] for r in checked["rows"][9:12]], ["unknown", "unknown", "center"])


class ReportChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.dest = self.folder / "本次实拍"

    def test_html_suppressed_but_json_diagnostic(self):
        result = displaced()
        dangerous = "</script><script>untrusted()</script>"
        result["rows"][0].update(file=dangerous, chips=["AA=="] * 3)
        page = tri_field.write(result, self.dest)
        html = page.read_text("utf8")
        self.assertNotIn(dangerous, html)
        self.assertLess(html.index('role="alert"'), html.index('id="group"'))
        body = embedded(html)
        self.assertIn("chips", body["rows"][0])
        self.assertTrue(all(r["display"] == "unknown" and r["index"] is None and r["ratios"] is None
                            and "guarded" not in r and "raw" not in r for r in body["rows"]))
        data = json.loads(page.with_name("readings.json").read_text("utf8"))
        self.assertNotIn("chips", data["rows"][0])
        self.assertEqual(data["field_guard"]["issues"][0]["file"], dangerous)
        r = next(t for t in data["rows"] if t["file"] == "SYN_13.png")
        self.assertEqual((r["display"], r["guarded"]), ("unknown", "near"))
        self.assertIsNotNone(r["index"])
        with self.assertRaises(FileExistsError):
            tri_field.write(result, self.dest)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js 执行随附网页")
    def test_html_controls_and_every_summary(self):
        if __package__:
            from .test_tri_ux import execute
        else:
            from test_tri_ux import execute
        html = tri_field.write(displaced(), self.dest).read_text("utf8")
        prelude = 'document.getElementById("data").textContent=' + json.dumps(json.dumps(embedded(html))) + ';'
        actual = execute(html, """
const text=t=>t.children.map(r=>r.children.map(c=>c.textContent));
const states=[];
for(const g of groups){
 $("group").value=g; select();
 for(let n=0;n<scope.length;++n){
  view(n);states.push([$("mainLabel").textContent,$("idx").textContent,
   $("cards").children[0].children[1].textContent,$("info").textContent,$("reason").textContent]);
 }
}
console.log(JSON.stringify([states,text($("table").children[1]),text($("all").children[1])]));
""", prelude)
        states, counts, table = actual
        self.assertEqual(len(states), 27)
        self.assertEqual(counts, [["A01", 9, 0, 0, 0, 9], ["B01", 9, 0, 0, 0, 9]])
        self.assertTrue(all(r[:3] == ["未知", "方向指数　—", "比值 —"] for r in states))
        self.assertTrue(all(r[2:4] == ["—", "未知"] for r in table))
        self.assertIn("位置偏移", states[0][4])
        self.assertIn("参考需重拍", states[12][3])

    def test_actual_reader_and_invalid_images(self):
        src = self.folder / "试拍"
        for i, group in enumerate(("NEAR", "MF", "FAR", "A01", "B01")):
            (src / group).mkdir(parents=True)
            for n in range(3 if i < 3 else 1):
                Image.new("L", (150, 150), i * 10 + n).save(src / group / f"{n}.png")
        with redirect_stdout(StringIO()):
            tri_field.main(["--input", str(src), "--out", str(self.dest)])
        data = json.loads((self.dest / "readings.json").read_text("utf8"))
        self.assertFalse(data["field_guard"]["calibrated"])
        self.assertEqual(len(data["field_guard"]["issues"]), 9)
        self.assertTrue(all(t["display"] == "unknown" for t in data["rows"]))

    def test_gui_uses_same_protection_and_preserves_arguments(self):
        tk = MagicMock()
        tk.filedialog.askdirectory.return_value = str(self.folder)
        with patch.dict(sys.modules, {"tkinter": tk}), patch.object(tri_session, "session",
                return_value=displaced()) as reader, patch.object(tri_field.webbrowser, "open") as show, \
                redirect_stdout(StringIO()):
            tri_field.main(["--exiftool", "test", "--show-charts", "--out", str(self.dest)])
        reader.assert_called_once_with(self.folder, True, "test")
        page = self.dest / "index.html"
        show.assert_called_once_with(page.resolve().as_uri())
        self.assertTrue(embedded(page.read_text("utf8"))["field_guard"]["suppressed"])
        tk.Tk.return_value.destroy.assert_called_once()

    def test_protected_destinations_and_demo(self):
        with patch.object(tri_session, "ROOT", self.folder), patch.object(tri_session, "session") as read:
            for dest, error in ((self.folder, FileExistsError), (self.folder / "night-lab/x", ValueError)):
                with self.assertRaises(error):
                    tri_field.main(["--input", "试拍", "--out", str(dest)])
            read.assert_not_called()
        demo = json.loads(DEMO.read_text("utf8"))
        with patch.object(tri_session, "demo", return_value=demo), redirect_stdout(StringIO()):
            tri_field.main(["--demo", "--out", str(self.dest)])
        original = tri_session.write(demo, self.folder / "对照")
        for name in ("index.html", "readings.json"):
            self.assertEqual((self.dest / name).read_bytes(), original.with_name(name).read_bytes())


if __name__ == "__main__":
    unittest.main()
