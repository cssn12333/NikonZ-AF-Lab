"""Small exhaustive checks, corrupt inputs and a synthetic sign reversal."""
import csv
import hashlib
import itertools
import json
import tempfile
import unittest
from fractions import Fraction
from html.parser import HTMLParser
from pathlib import Path
from statistics import median
from unittest.mock import Mock, patch

from afnight import raters as rr


def sample(pairs):
    """Each pair contains two runs of (first mark, second mark) tuples."""
    m = dict(schema=1, demo=True, session="a"*24, records=[])
    people = [dict(schema=1, session=m["session"], marks={}, finished=True) for _ in range(2)]
    for i, pair in enumerate(pairs, 1):
        for side, run in zip("AB", pair, strict=True):
            for j, marks in enumerate(run, 1):
                k = f'F{1 + len(m["records"]):04}'
                m["records"].append(dict(run=side+str(i), id=k, frame=j,
                                         pairVerified=True, breakBefore=False))
                for p, mark in zip(people, marks, strict=True):
                    p["marks"][k] = mark
    return m, *people


def enumerate_rates(run, cut, full):
    cells = []
    for p, q in run:
        if 3 in (p, q):
            if full:
                cells.append({0, 1})
        else:
            cells.append({int(p <= cut), int(q <= cut)})
    return {Fraction(sum(s), len(s)) for s in itertools.product(*cells) if s}


def enumerate_deltas(a, b, cut, full):
    return {100*(x-y) for x in enumerate_rates(a, cut, full) for y in enumerate_rates(b, cut, full)}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "a":
            self.links.append(dict(attrs)["href"])


class Ratings(unittest.TestCase):
    def test_matrix_and_unknowns(self):
        m, a, b = sample([(list(itertools.product(range(4), repeat=2)), [(3, 3)])])
        m["records"].reverse()
        b["marks"] = dict(reversed(b["marks"].items()))
        result, tables = rr.calculate(m, a, b)
        self.assertEqual([r["count"] for r in tables["matrix"]], [1]*15+[2])
        c = result["counts"]
        self.assertEqual((c["both"], c["only_one"], c["only_two"], c["neither"]), (9, 3, 3, 2))
        self.assertEqual((c["strict_diff"], c["usable_diff"], c["sharp_soft"]), (4, 4, 2))
        self.assertEqual((c["same_all"], c["same_known"]), (5, 3))
        self.assertEqual([f["frame"] for f in tables["frames"]], [*range(1, 17), 1])
        self.assertEqual(sum(f["strict_diff"] is None for f in tables["frames"]), 8)
        for key in rr.STANDARDS:
            self.assertEqual(result["criteria"][key]["common"]["valid"], 0)
            self.assertEqual(result["criteria"][key]["full"]["valid"], 1)

    def test_all_single_frame_pairs_and_thresholds(self):
        cells = list(itertools.product(range(4), repeat=2))
        pairs = [([x], [y]) for x in cells for y in cells]
        _, tables = rr.calculate(*sample(pairs))
        for cut, name in enumerate(rr.STANDARDS):
            rows = [r for r in tables["pairs"] if r["criterion"] == name]
            for (a, b), row in zip(pairs, rows, strict=True):
                for group in ("common", "full"):
                    diffs = enumerate_deltas(a, b, cut, group == "full")
                    self.assertEqual((row[group+"_lo_pp"], row[group+"_hi_pp"]),
                                     (min(diffs, default=None), max(diffs, default=None)))

    def test_paired_median_extremes_and_missing_pair(self):
        pairs = [([(0, 1), (1, 2), (2, 2)], [(0, 0), (3, 0)]),
                 ([(1, 1), (2, 0)], [(2, 1), (1, 1), (0, 0)]),
                 ([(3, 0)], [(1, 1), (2, 2)])]
        m, a, b = sample(pairs)
        result = rr.calculate(m, a, b)[0]["criteria"]
        reversed_people = rr.calculate(m, b, a)[0]["criteria"]
        for cut, name in enumerate(rr.STANDARDS):
            q, reverse = result[name], reversed_people[name]
            self.assertEqual(q["one"]["valid"], 2)
            self.assertEqual(q["two"]["valid"], 3)
            self.assertEqual(q["two_common"]["valid"], 2)
            self.assertEqual(q["one"], reverse["two"])
            self.assertEqual(q["two_common"], reverse["one_common"])
            for group in ("common", "full"):
                pools = [enumerate_deltas(x, y, cut, group == "full") for x, y in pairs]
                choices = itertools.product(*(pool for pool in pools if pool))
                expected = {median(choice) for choice in choices}
                self.assertEqual((q[group]["lo_pp"], q[group]["hi_pp"]),
                                 (float(min(expected)), float(max(expected))))
                self.assertEqual(q[group], reverse[group])

    def test_no_known_frames(self):
        result, tables = rr.calculate(*sample([([(3, 3)], [(3, 3)])]))
        for key in rr.STANDARDS:
            q = result["criteria"][key]
            self.assertIsNone(q["one"]["median_pp"])
            self.assertIsNone(q["common"]["lo_pp"])
            self.assertEqual((q["full"]["lo_pp"], q["full"]["hi_pp"]), (-100, 100))
        page = rr.render(result, tables)
        self.assertIn("无可判帧", page)
        self.assertIn("逐张相同", page)

    def test_reject_wrong_inputs(self):
        m, a, b = sample([([(0, 1)], [(3, 2)])])
        for change in [dict(session="b"*24), dict(marks={}), dict(finished=False), dict(demo=False),
                       dict(schema=True), dict(marks={**b["marks"], "F0100": 0}),
                       dict(marks={**b["marks"], "F0001": True}),
                       dict(marks={**b["marks"], "F0001": 4})]:
            with self.assertRaises(ValueError):
                rr.calculate(m, a, {**b, **change})
        for change in [dict(id="F0001"), dict(run="B02"), dict(frame=0), dict(pairVerified="true")]:
            bad = dict(m, records=[m["records"][0], dict(m["records"][1], **change)])
            with self.assertRaises(ValueError):
                rr.calculate(bad, a, b)

    def test_payload_binding(self):
        m, _, _ = sample([([(0, 0)], [(0, 0)])])
        m["refs"] = [{"file": "hidden"}]
        payload = {k: v for k, v in m.items() if k != "session"}
        for key in ("records", "refs"):
            payload[key] = [dict(r, img="demo_png") for r in m[key]]
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        m["session"] = payload["session"] = hashlib.sha256(raw).hexdigest()[:24]
        page = (rr.MARKER+json.dumps(payload)+"</script>").encode()
        rr.verify_page(page, m)
        for bad in [page.replace(b"demo_png", b"fake_png", 1), page+page, page[:-1], b"nothing"]:
            with self.assertRaises(ValueError):
                rr.verify_page(bad, m)
        with self.assertRaises(ValueError):
            rr.verify_page(page, dict(m, records=m["records"][::-1]))

    def test_optional_csv_and_page_detection(self):
        source = rr.DEMO/"blind"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manifest = base/"manifest.json"
            manifest.write_bytes((source/manifest.name).read_bytes())
            labels = source/"labels.json"
            second = rr.EXAMPLE/"labels-2.json"
            one_csv = source/"labels.csv"
            out = base/"report"
            with self.assertRaises(ValueError):
                rr.export(manifest, labels, second, out, second_csv=one_csv)
            self.assertFalse(out.exists())
            page = base/"review.html"
            page.write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                rr.export(manifest, labels, second, out)
            self.assertFalse(out.exists())
            page.write_bytes((rr.DEMO/"blind.html").read_bytes())
            rr.export(manifest, labels, second, out, first_csv=one_csv)
            report = json.loads((out/"report.json").read_text("utf8"))
            self.assertTrue(report["payload_verified"])
            self.assertEqual(report["sha256"]["one_csv"], hashlib.sha256(one_csv.read_bytes()).hexdigest())

    def test_paths_privacy_and_identical_marks(self):
        m, a, _ = sample([([(1, 2)], [(3, 3)])])
        secret = "private-file-xyz.jpg"
        m["records"][0].update(file=secret, meta=dict(SerialNumber=secret))
        m["warnings"] = [secret]
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp)/name for name in ("manifest.json", "one.json", "two.json", "new")]
            manifest, one, two, out = files
            for f, doc in ((manifest, m), (one, a)):
                f.write_bytes(rr.canonical(doc))
            two.write_bytes(b'{"marks":{},"marks":{}}')
            with self.assertRaisesRegex(ValueError, "重复键"):
                rr.export(*files)
            with self.assertRaisesRegex(ValueError, "同一文件"):
                rr.export(manifest, one, one, out)
            self.assertFalse(out.exists())
            two.write_bytes(one.read_bytes())
            page = rr.export(*files)
            for f in out.iterdir():
                text = f.read_text("utf8")
                for value in [secret, m["session"], tmp]:
                    self.assertNotIn(value, text)
            self.assertIn("逐张相同", page.read_text("utf8"))
            self.assertIn("无法重算会话指纹", page.read_text("utf8"))
            with self.assertRaises(FileExistsError):
                rr.export(*files)

    def test_local_dialog_selection_and_cancel(self):
        # Stand-ins only. No GUI, browser profile or download directory is used.
        tk = Mock()
        tk.filedialog.askopenfilename.side_effect = ["", str(rr.DEMO/"blind"/"manifest.json"),
                                                     str(rr.EXAMPLE/"labels-1.json"),
                                                     str(rr.EXAMPLE/"labels-2.json")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"review"
            with (patch.dict("sys.modules", {"tkinter": tk}),
                  patch("sys.argv", ["raters", "--out", str(out)]),
                  patch("builtins.print"), patch.object(rr.webbrowser, "open") as browser):
                rr.main()
                self.assertFalse(out.exists())
                browser.assert_not_called()
                rr.main()
                tk.messagebox.showerror.assert_not_called()
                browser.assert_called_once_with((out/"index.html").resolve().as_uri())
                self.assertTrue((out/"index.html").is_file())
                self.assertEqual(tk.Tk.return_value.destroy.call_count, 2)

    def test_reversal_demo_reproduction(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"demo"
            path = rr.demo(out)
            expected = {"index.html", "matrix.csv", "runs.csv", "frames.csv", "pairs.csv", "report.json"}
            self.assertEqual({f.name for f in out.iterdir()}, expected)
            for name in expected:
                self.assertEqual((out/name).read_bytes(), (rr.EXAMPLE/name).read_bytes(), name)
            report = json.loads((out/"report.json").read_text("utf8"))
            self.assertTrue(report["demo"] and report["payload_verified"])
            c = report["counts"]
            self.assertEqual((c["n"], c["same_all"], c["both"], c["same_known"]), (24, 21, 21, 19))
            self.assertEqual((c["sharp_soft"], c["strict_diff"], c["usable_diff"]), (2, 2, 0))
            strict = report["criteria"]["strict"]
            self.assertEqual(strict["one"]["median_pp"], 10)
            self.assertAlmostEqual(strict["two"]["median_pp"], -25/3)
            self.assertAlmostEqual(strict["one_common"]["median_pp"], 35/3)
            self.assertEqual(strict["common"]["direction"], "可反转")
            self.assertEqual(strict["full"]["hi_pp"], 25)
            self.assertAlmostEqual(strict["full"]["lo_pp"], -50/3)
            usable = report["criteria"]["usable"]
            self.assertEqual((usable["common"]["lo_pp"], usable["common"]["hi_pp"]), (5, 5))
            with (out/"frames.csv").open(encoding="utf8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["id"] for r in rows if r["strict_diff"] == "1"], ["F0024", "F0011"])
            self.assertEqual(sum(r["strict_diff"] == "" for r in rows), 3)
            self.assertTrue(all(r["demo"] == "True" for r in rows))
            page = path.read_text("utf8")
            for key in ("F0024", "F0011", "F0020", "方向相反", "default-src 'none'"):
                self.assertIn(key, page)
            parser = Links()
            parser.feed(page)
            parser.close()
            self.assertEqual(set(parser.links), expected-{"index.html"})
            self.assertFalse({"script", "img", "iframe", "link", "object"} & set(parser.tags))


if __name__ == "__main__":
    unittest.main()

