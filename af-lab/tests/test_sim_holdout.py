"""Cross-check the independent timeline against the frozen baseline."""
import unittest

from aflab.sim_holdout import Case, PAIRS, PHASES, aggregate, cases, inputs, paired, trajectory
from aflab.sim_model import Config, EXPOSURE_PHASES_MS, simulate


class HoldoutTests(unittest.TestCase):
    def test_v1_timeline_agreement(self):
        cfg = Config()
        for scene in ("approach", "stop", "reverse", "distractor", "switch"):
            case = Case(scene, 1.0, 280 if scene == "distractor" else 0, cfg.sigma)
            samples = inputs(case, cfg, 20261213, 0)
            for policy in ("hold", "cv5", "guard5"):
                positions = trajectory(case.truth(0), cfg, samples, policy)
                for row in simulate(scene, cfg, policy, 20261213):
                    t = row["t_ms"]
                    self.assertAlmostEqual(positions[t], row["lens_q"], delta=1e-12)
                    self.assertAlmostEqual(case.truth(t), row["true_q"], delta=1e-12)
                    self.assertEqual(case.masked(t), row["status"] == "hidden")

    def test_unseen_grid(self):
        grid = list(cases())
        self.assertEqual(len(set(grid)), 66)
        self.assertEqual(len(grid), 66)
        self.assertFalse(set(PHASES) & set(EXPOSURE_PHASES_MS))
        self.assertTrue(all(0 < phase < Config().sample_ms for _, phase in PAIRS))
        self.assertFalse({c.sigma for c in grid} & {0, .001, .003, .006})
        self.assertNotIn(280, {c.occlusion_ms for c in grid})

    def test_pair_denominators(self):
        case = Case("distractor", .65, 600, .0006)
        trials = list(paired(case))
        result = aggregate(case, trials)
        self.assertEqual(result["first_n"], len(PAIRS) * len(PHASES))
        self.assertEqual(result["post_n"], 144)
        self.assertLess(result["post_n"], result["all_n"])
        self.assertAlmostEqual(result["post_delta_pp"],
                               result["post_test_pct"] - result["post_base_pct"])


if __name__ == "__main__":
    unittest.main()
