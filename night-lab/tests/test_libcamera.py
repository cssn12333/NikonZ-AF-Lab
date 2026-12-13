"""公开 C++ 观测表、边界值、信息顺序与合成曝光的交叉检验。"""
from collections import defaultdict
import unittest

from afnight import libcamera as lc


class TestLibcamera(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = defaultdict(list)
        for row in lc.replay():
            cls.groups[row["case"]].append(row)

    def test_original_records(self):
        results = lc.read("upstream.csv")
        self.assertEqual(len(results), 475)
        self.assertEqual(len(lc.cases()), 25)
        self.assertEqual(results, lc.replay())
        files = lc.read("sources.csv")
        self.assertEqual(len(set(r["path"] for r in files)), 9)
        self.assertEqual({r["commit"] for r in files}, {lc.REV})

    def test_causal_prefixes(self):
        for name, (meta, inputs) in lc.cases().items():
            for count in (1, 5, len(inputs) - 1):
                prefix = list(lc.record(name, *meta, inputs[:count]))
                self.assertEqual(prefix, self.groups[name][:count])
            self.assertEqual(self.groups[name][0]["before_D"], "")
            for before, after in zip(self.groups[name], self.groups[name][1:]):
                self.assertEqual(before["command_D"], after["before_D"])

    def test_quality(self):
        def reduce(count, strength):
            return lc.Input(-32, strength, count, 100, 100).aggregate()
        self.assertEqual(reduce(32, 15), (0., 0.))
        self.assertEqual(reduce(32, 16), (-32., 8.))
        self.assertEqual(reduce(3, 16), (0., 0.))
        self.assertEqual(reduce(4, 16), (-32., 1.))
        self.assertEqual(reduce(32, 1023), (-32., 504.))
        seq = self.groups["partial"]
        self.assertEqual([float(x["confidence"]) for x in seq[-5:]], [7.5]*4 + [8.])
        self.assertEqual([int(x["same"]) for x in seq[-5:]], [0, 1, 2, 3, 4])
        self.assertEqual(float(seq[-1]["command_D"]), 1.256)
        with self.assertRaises(ValueError):
            reduce(33, 128)

    def test_same_request_two_verdicts(self):
        a, b = (self.groups[k][-1] for k in ("slew", "over"))
        self.assertEqual(a["command_D"], b["command_D"])
        self.assertEqual(float(a["command_D"]), 2.5)
        self.assertEqual([a["reported"], b["reported"]], ["Focused", "Scanning"])
        self.assertEqual(float(self.groups["small"][-1]["command_D"]), 1.013824)
        self.assertEqual(self.groups["limit"][15]["reported"], "Scanning")
        self.assertEqual(self.groups["limit"][16]["reported"], "Failed")
        self.assertEqual(self.groups["limit"][-1]["reported"], "Failed")

    def test_drop_and_change(self):
        for name, low, change in (("contrast", 15, 10), ("red", 15, 10), ("moving", 20, 10),
                                  ("cold", 15, 10), ("fast", 11, 8), ("auto_low", 6, 0),
                                  ("auto_fast", 4, 0)):
            seq = self.groups[name]
            self.assertEqual({r["scan"] for r in seq[:-1]}, {"Pdaf"})
            self.assertEqual((seq[-1]["scan"], int(seq[-1]["low"]), int(seq[-1]["change"])),
                             ("Coarse2", low, change))
            self.assertEqual(seq[-1]["reported"], "Scanning")
        self.assertEqual(self.groups["moving"][19]["change"], "1")
        self.assertEqual(self.groups["recovery"][22]["change"], "9")
        self.assertEqual(self.groups["recovery"][23]["change"], "0")
        self.assertFalse(lc.changed((100,), (79,)))
        self.assertTrue(lc.changed((78,), (100,)))

    def test_preserved_state(self):
        for name in ("stale", "absent", "brief", "boundary", "recovery"):
            block = self.groups[name][-20:]
            self.assertEqual({r["reported"] for r in block}, {"Focused"})
            self.assertEqual({float(r["command_D"]) for r in block}, {1.48})
            self.assertEqual(block[-1]["low"], "20")
        self.assertEqual({r["reported"] for r in self.groups["zero"]}, {"Scanning"})
        self.assertEqual([r["same"] for r in self.groups["recheck"][-4:]], ["0", "1", "2", "3"])
        self.assertEqual(float(self.groups["recheck"][-1]["command_D"]), 1.)

    def test_auto_remaining(self):
        for name, n in (("auto_tail", 11), ("auto_interrupt", 16)):
            block = self.groups[name]
            self.assertEqual(len(block), n)
            self.assertEqual({float(r["command_D"]) for r in block}, {1.})
            self.assertEqual(block[5]["internal"], "Focused")
            self.assertEqual({r["reported"] for r in block[:-1]}, {"Scanning"})
            self.assertEqual((block[-1]["reported"], block[-1]["scan"]), ("Focused", "Idle"))
            self.assertEqual([int(r["steps"]) for r in block[-5:]], [3, 2, 1, 0, 0])

    def test_stop_at_scan(self):
        meta, observations = lc.cases()["contrast"]
        with self.assertRaises(ValueError):
            list(lc.record("long", *meta, observations + observations[-1:]))

    def test_exposure_pairs(self):
        data = list(lc.exposures(lc.replay()))
        self.assertEqual(data, lc.read("exposure.csv"))
        self.assertEqual(len(data), 110)
        seen = {}
        for row in data:
            t, lag = int(row["call"]), int(row["lag"])
            past = self.groups[row["case"]][t - lag - 1]
            self.assertEqual(float(past["command_D"]), float(row["simulated_D"]))
            seen[row["case"], row["world"], lag, t] = float(row["abs_error_D"])
        self.assertEqual(seen["stale", "still", 1, 9], .5)
        self.assertEqual(seen["stale", "still", 1, 10], .02)
        self.assertEqual(seen["stale", "still", 3, 10], .5)
        self.assertEqual(seen["stale", "approach", 1, 29], .52)
        self.assertEqual(seen["zero", "still", 1, 25], 0.)


if __name__ == "__main__":
    unittest.main()
