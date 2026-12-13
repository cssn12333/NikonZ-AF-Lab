"""随附分母与原始 Z8 文件的独立核对。全部用真实记录。"""
from __future__ import annotations

from collections import Counter
import csv
from pathlib import Path
import sqlite3
import unittest
from xml.etree import ElementTree as ET

from afnight import z8_confounds as audit

LOCAL = Path(__file__).resolve().parents[2] / "private/data/z8"


def read(name):
    with (audit.EXAMPLES / (name + ".csv")).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def total(rows, *columns):
    return tuple(sum(int(x[k]) for x in rows) for k in columns)


class Summaries(unittest.TestCase):
    def test_coverage(self):
        runs = read("support")
        self.assertEqual(len(runs), 34)
        self.assertEqual(total(runs, "n", "usable", "zero", "pull", "missing_score",
                               "fallback", "missing_position", "missing_distance", "bird_control"),
                         (1651, 1617, 40, 37, 6, 28, 10, 199, 1286))
        self.assertEqual([r["burst"] for r in runs if 0 < int(r["zero"]) < int(r["n"])],
                         ["B03", "B04", "B05", "B14"])
        self.assertTrue(all(r["states"] == r["exposure_kinds"] == "1" for r in runs))

    def test_status(self):
        groups = read("flags")
        self.assertEqual(total(groups, "n", "usable", "at_end"), (1651, 1617, 34))
        for row in groups:
            if not row["status"]:
                self.assertEqual((row["n"], row["lock"], row["hold"]), ("6", "", ""))
                continue
            status = "2" if row["mode"] == "AF-C" else "1"
            self.assertEqual(row["status"], status)
            self.assertEqual(row["lock"], str(int(status == "2")))
        cross = {(r["result"], r["hold"]): int(r["n"]) for r in groups
                 if r["mode"] == "AF-C" and r["status"]}
        self.assertEqual(cross, {("0","0"):34, ("0","1"):6, ("1","0"):4, ("1","1"):1429})

    def test_order_control(self):
        rows = read("pairs")
        for label, expected in (("distance", (389, 22, 65, 384, 0, 385)),
                                ("near", (36, 3, 36, 34, 0, 35)),
                                ("equal", (0, 0, 0, 0, 0, 0)),
                                ("allow_box_change", (2, 2, 2, 2, 0, 2)),
                                ("adjacent", (4, 4, 4, 2, 0, 3))):
            group = [r for r in rows if r["subset"] == label]
            self.assertEqual(len(group), 4)
            self.assertEqual(total(group, "pairs", "zero_rows", "one_rows", "higher_one", "ties",
                                   "later_one"), expected)

    def test_transitions(self):
        rows = read("changes")
        self.assertEqual(Counter(r["field"] for r in rows), {"focus_result":5, "lock_hold_bit":7})
        self.assertTrue(all(int(r["curr"]) == int(r["prev"])+1 for r in rows))
        ends = [r for r in rows if r["field"] == "lock_hold_bit" and r["stop"] == "0"]
        self.assertEqual(len(ends), 4)
        self.assertTrue(all(r["at_end"] == "1" for r in ends))
        for name in ("B03", "B04", "B05"):
            up = [r for r in rows if r["burst"] == name and r["stop"] == "1"]
            self.assertEqual([r["field"] for r in up], ["lock_hold_bit", "focus_result"])
            self.assertEqual(up[0]["curr"], up[1]["prev"])
            self.assertGreater(float(up[0]["score_ratio"]), float(up[1]["score_ratio"]))
        self.assertEqual(len(ET.parse(audit.EXAMPLES / "changes.svg").findall(".//{*}circle")), 16)

    def test_cells_do_not_reuse_photographs(self):
        rows = read("repeat")
        used = set()
        for row in rows:
            ids = [(row["burst"], int(x)) for x in row["frames"].split()]
            self.assertEqual(ids, sorted(set(ids)))
            self.assertFalse(used.intersection(ids))
            used.update(ids)
            self.assertEqual(len(ids), int(row["n"]))
            self.assertGreaterEqual(float(row["full_ratio"]), float(row["first_ratio"]))
        self.assertEqual((len(used), len(rows), len({r[0] for r in used})), (506, 181, 25))
        self.assertEqual(total(rows, "first_2x", "full_2x"), (2, 4))
        self.assertEqual(Counter(r["burst"] for r in rows if r["full_2x"] == "1"),
                         {"B17":1, "B28":2, "B30":1})


@unittest.skipUnless(all((LOCAL / k).is_file() for k in audit.PINS), "未随包提供上游三份数据表")
class OriginalTables(unittest.TestCase):
    def test_regenerate(self):
        runs = audit.load(LOCAL)
        for name, rows in audit.tables(runs).items():
            self.assertEqual(audit.render(rows), (audit.EXAMPLES / name).read_text("utf8"))
        self.assertEqual(audit.plot(runs), (audit.EXAMPLES / "changes.svg").read_text("utf8"))
        self.assertEqual([g[2]["i"] for g in audit.aligned(runs)], [11, 9, 17, 32])

    def test_sql_independent(self):
        with (LOCAL / "frames_cleaned.csv").open(encoding="utf-8-sig", newline="") as f:
            records = list(csv.DictReader(f))
        columns = "burst_id frame_in_burst focus_mode focus_result af_focus_status af_focus_status_name lock_flag box_tenengrad hw_lens_enc_clean dma_fallback_flag af_w af_h af_x af_y box_w box_h iso shutter_s fnumber lens_dist_code".split()
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE raw(" + ",".join(columns) + ")")
        conn.executemany("INSERT INTO raw VALUES (" + ",".join("?" for k in columns) + ")",
                         [[r[k] for k in columns] for r in records])
        checks = conn.execute("""
            SELECT focus_mode, af_focus_status, af_focus_status_name, lock_flag, COUNT(*)
            FROM raw WHERE af_focus_status != '' GROUP BY 1,2,3,4 ORDER BY 1
        """).fetchall()
        self.assertEqual(checks, [("AF-C","2","IN_FOCUS_LOCKED","1",1473),
                                  ("AF-S","1","DRIVING","0",172)])
        rows = conn.execute("""
            WITH ok AS (
              SELECT *, CAST(box_tenengrad AS REAL) AS score,
                     CAST(frame_in_burst AS INT) AS i, CAST(hw_lens_enc_clean AS INT) AS code
              FROM raw WHERE dma_fallback_flag='0' AND hw_lens_enc_clean != ''
                   AND lens_dist_code != '' AND CAST(box_tenengrad AS REAL)>0
            )
            SELECT burst_id, COUNT(*), SUM(p.score>n.score), SUM(p.i>n.i), SUM(p.code=n.code),
                   SUM(ABS(p.i-n.i)=1), SUM(ABS(p.code-n.code)<10)
            FROM ok p JOIN ok n USING (burst_id,af_w,af_h,af_x,af_y,box_w,box_h,iso,shutter_s,
                                       fnumber,lens_dist_code)
            WHERE p.focus_result='1' AND n.focus_result='0' GROUP BY burst_id ORDER BY 1
        """).fetchall()
        self.assertEqual(rows, [("B03",112,112,112,0,1,0), ("B04",126,126,126,0,1,14),
                                ("B05",147,146,147,0,1,21), ("B14",4,0,0,0,1,1)])


if __name__ == "__main__":
    unittest.main()
