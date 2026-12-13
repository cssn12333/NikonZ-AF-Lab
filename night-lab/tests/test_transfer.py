from pathlib import Path
import hashlib, json, tempfile, unittest
import numpy as np
from afnight import transfer as t, transfer_stats as st, transfer_view as view


class TestTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main,cls.matrix,cls.grid,cls.ref=st.audit(t.ROOT)

    def test_protocol_and_code(self):
        for name,expected in json.loads((t.ROOT/"frozen.json").read_text("utf8")).items():
            path=(t.ROOT if name.endswith(".json") else Path(t.__file__).parent)/name
            self.assertEqual(hashlib.sha256(path.read_text("utf8").encode()).hexdigest(),expected)

    def test_inputs(self):
        self.assertEqual(t.metres("1.8m"),"1.8")
        self.assertEqual(t.metres("1.8"),"1.8")
        for value in ("1.8mm","30","2.4m","1,8","unknown"):
            with self.assertRaises(ValueError):t.metres(value)
        inv=st.READ(t.ROOT/"manifest.csv")
        self.assertEqual(len(inv),28)
        self.assertEqual(sum(int(x["declared"]) for x in inv if x["use"]=="unavailable"),400)
        self.assertEqual(sum(int(x["declared"]) for x in inv if x["use"]=="included"),5014)
        self.assertEqual(len({x["member_sha256"] for x in inv if x["member_sha256"]}),25)

    def test_paired_noise(self):
        seq=[(0,t.F(4))]*9
        a=t.measure(seq,2,4)
        self.assertEqual(a.shape,(9,129))
        np.testing.assert_array_equal(a,t.measure(seq,2,4))
        np.testing.assert_array_equal(a[:,0],.25)
        np.testing.assert_array_equal(a[0],.25)
        np.testing.assert_array_equal(a[1,1:65],a[1,65:])
        self.assertFalse(np.array_equal(a,t.measure(seq,2,5)))
        x,e=a[:,1:65]-.25,a[:,65:]-.25
        np.testing.assert_allclose(e[2:],.85*e[1:-1]+np.sqrt(1-.85**2)*x[2:],atol=1e-16,rtol=0)

    def test_counts(self):
        self.assertEqual(self.ref,json.loads((t.ROOT/"summary.json").read_text("utf8")))
        s=self.ref["full"]
        self.assertEqual((s["runs"],s["trajectories"],s["shots"],s["visible"],s["draws"]),(25,5010,157103,73707,64))
        self.assertEqual((s["wins"],s["ties"],s["losses"]),(4099,41,870))
        self.assertEqual((s["old"],s["fast"],s["slow"],s["both"]),(4325970,5213092,5772872,5957563))
        self.assertEqual((s["first_slow"],s["first_fast"]),(94621,172926))
        self.assertEqual(s["reversal_bounds_of_28"],[25,28])
        self.assertEqual(sum(k["slow_in"]>k["fast_in"] for k in self.main),24)
        self.assertTrue(all(k["both"]>k["slow"] for k in self.main))
        self.assertEqual(self.ref["without_revised"]["reversals"],24)

    def test_sensitivity(self):
        self.assertEqual(len(self.grid),1920)
        self.assertEqual(len(self.matrix),192)
        reversals=[r for r in self.matrix if r["old"]<r["fast"]<r["slow"]]
        self.assertEqual(len(reversals),23)
        self.assertEqual({r["noise"] for r in reversals},{"iid"})
        self.assertTrue(all(r["slow"]<r["both"] for r in self.matrix))
        for row in self.matrix:
            self.assertLessEqual(abs(row["gain_pp"]),100)
        self.assertEqual(len({(x["run"],x["shots"]) for x in self.main}),25)

    def test_exact_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/"out"
            st.summarize(t.ROOT,d)
            for f in d.iterdir():
                self.assertEqual((t.ROOT/f.name).read_bytes(),f.read_bytes(),f.name)
            self.assertEqual(len(list(d.iterdir())),4)

    def test_offline_page(self):
        html=view.build()
        self.assertNotIn("@@",html)
        self.assertIn("5010",html)
        self.assertIn("5772872",html)
        self.assertNotIn("fetch(",html)
        self.assertEqual(html,(t.ROOT/"index.html").read_text("utf8"))


if __name__=="__main__":unittest.main()
