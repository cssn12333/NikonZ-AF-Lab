"""The warmup viewer should be a literal rendering of paired table counts."""
import csv,json,re,unittest
from afnight import warmup_view as view


class WarmupView(unittest.TestCase):
    def test_source_and_default_table(self):
        page=view.build()
        self.assertEqual(page,(view.ROOT/"index.html").read_text("utf8"))
        self.assertNotIn('@@',page)
        self.assertNotIn('fetch(',page)
        data=json.loads(re.search(r'const data=(\{[^\n]+\}),get=id=>',page)[1])
        self.assertEqual(len(data),32)
        with (view.ROOT/"summary.csv").open(encoding="utf8",newline="") as f:
            source=list(csv.DictReader(f))
        self.assertEqual(len(source),34)
        for row in source:
            if row["mode"]=="history":continue
            arms=data["/".join(row[k] for k in ("phase","k","mode"))]
            for values,denom,suffix in zip(arms,["shots","visible"],["","_in"],strict=True):
                self.assertEqual(values,[int(row[denom])]+[int(row[k+suffix]) for k in ["lead28","sec56","lead56"]])
        self.assertEqual(data["nominal/1/8"][0][1::2],[238671,238900])
        self.assertEqual(data["nominal/1/0"][0][:2],[5010,78306])
        for arm in data["early/1/0"]:self.assertEqual(len(set(arm[1:])),1)
