"""Physics, timing, causality and output checks for the synthetic bench."""
from dataclasses import replace
from random import Random
import unittest

from aflab.sim import summarize
from aflab.sim_model import (
    Config, Plant, POLICIES, SCENES, commands, exposure_times, observations,
    predict, second_error_floor, simulate, speed_only_ceiling, true_q,
)


class TimingTests(unittest.TestCase):
    def test_invalid_parameters(self):
        for invalid in (dict(sample_ms=0), dict(measure_ms=-1), dict(tau_ms=0),
                        dict(vmax=float("nan")), dict(tolerance=-0.1), dict(command_ms=1.2)):
            with self.assertRaises(ValueError):
                Config(**invalid)

    def test_asynchronous_exposures(self):
        times = exposure_times(17)
        self.assertEqual(len(times), 14)
        self.assertEqual(times[7], 1017)
        self.assertGreater(len({t % 20 for t in times}), 5)
        self.assertEqual({b - a for a, b in zip(times, times[1:])}, {142, 143})

    def test_wait_for_the_estimate_and_the_command(self):
        cfg = Config(measure_ms=21, command_ms=11, sigma=0)
        rows = list(simulate("approach", cfg, "hold", 0, phases=(32, 33)))
        # First sample at t=0 arrives at t=32. Probe a change at t=220 separately.
        self.assertEqual(rows[0]["arrival_ms"], 32)
        for row in rows:
            self.assertEqual(row["ready_ms"], row["sample_ms"] + 21)
            self.assertEqual(row["arrival_ms"], row["ready_ms"] + 11)
            self.assertLessEqual(row["arrival_ms"], row["t_ms"])
        commands_at_step = list(commands([(0, 1), (220, 0.5)], cfg, "hold"))
        self.assertEqual(commands_at_step[-1].arrival_ms, 252)

    def test_counterfactual_causality(self):
        # Stop/reverse diverge strictly after 1000. The observed branch can
        # change the plant only after the next reading AND both delays.
        cfg = Config()
        phases = (17, 50, 53)
        for policy in POLICIES:
            def series(scene):
                return [r["lens_q"] for r in simulate(scene, cfg, policy, 3, phases=phases)
                        if r["t_ms"] <= 1050]
            if policy == "future":
                self.assertNotEqual(series("stop"), series("reverse"))
            else:
                self.assertEqual(series("stop"), series("reverse"), policy)
        with self.assertRaises(ValueError):
            list(commands([], cfg, "cv5", future_q=lambda t: 1))
        with self.assertRaises(ValueError):
            predict([(30, 1)], 20, "cv5", cfg)

    def test_constant_q_velocity_extrapolation(self):
        cfg = Config()
        history = [(i, 0.2 + 0.0001 * i) for i in range(0, 81, 20)]
        for strategy in ("cv2", "cv5"):
            self.assertAlmostEqual(predict(history, 80, strategy, cfg),
                                   0.2 + 0.0001 * (80 + cfg.lead_ms))
        self.assertAlmostEqual(predict(history, 80, "fit5", cfg), history[-1][1])

    def test_missing_readings_and_recovery(self):
        cfg = Config(coast_ms=20)
        data = [(0, .25), (20, .26), (40, None), (60, None), (80, .32)]
        plan = list(commands(data, cfg, "cv5"))
        self.assertEqual(plan[2].target, plan[3].target)
        self.assertEqual(plan[3].observed_ms, 20)
        self.assertEqual(plan[4].target, .32)

    def test_guard_never_gets_visibility_or_truth(self):
        cfg = Config(sigma=0)
        plan = list(commands([(0, .25), (20, .125), (500, .125)], cfg, "guard5"))
        self.assertEqual([c.target for c in plan], [.25, .25, .125])

    def test_same_seed_and_read_only_exposures(self):
        cfg = Config()
        a = list(simulate("approach", cfg, "cv5", 1, phases=(17,)))
        b = list(simulate("approach", cfg, "cv5", 1))
        self.assertEqual(a, [r for r in b if r["phase_ms"] == 17])
        self.assertEqual(a, list(simulate("approach", cfg, "cv5", 1, phases=(17,))))
        self.assertNotEqual(a, list(simulate("approach", cfg, "cv5", 2, phases=(17,))))
        clean = list(observations("approach", cfg, 1))
        blocked = list(observations("occluded", cfg, 1))
        self.assertEqual(clean[59:], blocked[59:])


class PhysicsTests(unittest.TestCase):
    def test_static_no_noise(self):
        for policy in POLICIES:
            rows = list(simulate("static", Config(sigma=0), policy, 2))
            self.assertTrue(all(abs(r["error_q"]) < 1e-12 for r in rows))
            self.assertEqual(summarize(rows)["hit_pct"], 100)

    def test_motion_law(self):
        self.assertAlmostEqual(true_q("approach", 2000), .5)
        self.assertAlmostEqual(true_q("stop", 1700), 1/3)
        self.assertAlmostEqual(true_q("reverse", 1100), 1/3.1)

    def test_speed_acceleration_and_reversal_dwell(self):
        cfg = Config(vmax=.1, amax=20, reverse_ms=6)
        plant = Plant(.25)
        speeds = []
        for t in range(100):
            before_q, before_v = plant.q, plant.v
            plant.step(t, .5 if t < 50 else .1, cfg)
            self.assertLessEqual(abs(plant.q - before_q), cfg.vmax / 1000 + 1e-12)
            self.assertLessEqual(abs(plant.v - before_v), cfg.amax / 1000 + 1e-12)
            speeds.append(plant.v)
        forward_end = max(i for i, v in enumerate(speeds) if v > 0)
        backward_start = min(i for i, v in enumerate(speeds) if v < 0)
        self.assertGreaterEqual(backward_start - forward_end - 1, cfg.reverse_ms)

    def test_negligible_drive_limits(self):
        cfg = Config(tau_ms=1, vmax=1000, amax=1e6, reverse_ms=0)
        drive = Plant(.25)
        drive.step(0, .5, cfg)
        self.assertAlmostEqual(drive.q, .5)

    def test_two_frame_lower_bound(self):
        self.assertAlmostEqual(second_error_floor(.25, .4, 100, .2), .13)
        self.assertAlmostEqual(second_error_floor(.4, .25, 100, .2), .13)
        self.assertEqual(second_error_floor(.25, .4, 100, 2), 0)
        plant = Plant(.25)
        cfg = Config(vmax=.2)
        for t in range(100):
            plant.step(t, .4, cfg)
        self.assertGreaterEqual(abs(plant.q - .4), second_error_floor(.25, .4, 100, .2))

    def test_speed_ceiling_skips_impossible_frames(self):
        self.assertEqual(speed_only_ceiling(.2, [(100, .21), (200, .8), (300, .23)], .1, 0), 2)
        self.assertEqual(speed_only_ceiling(.2, [], .1, 0), 0)
        self.assertEqual(speed_only_ceiling(.2, [(100, .22)], .1, .01), 1)

    def test_speed_ceiling_vs_integer_exhaustion(self):
        # Integer intervals and speeds have integer endpoints. Exhaustively
        # enumerate the 3^5 motion paths on this independent test grid.
        rng = Random(114)
        for _ in range(30):
            targets = [rng.randint(3, 11) for _ in range(5)]
            tol = rng.choice([0, 1])
            paths = [(7, 0)]
            for q in targets:
                paths = [(p+d, n+(abs(p+d-q) <= tol))
                         for p, n in paths for d in (-1, 0, 1)]
            expected = max(n for p, n in paths)
            truth = [(i*1000, q) for i, q in enumerate(targets, 1)]
            self.assertEqual(speed_only_ceiling(7, truth, 1, tol), expected)

    def test_visibility_and_ceiling(self):
        for scene in SCENES:
            for policy in POLICIES:
                rows = list(simulate(scene, replace(Config(), vmax=.07), policy, 1))
                stats = summarize(rows)
                self.assertEqual(stats["visible"] + stats["hidden"], 56)
                self.assertEqual(stats["hidden"], 8 if scene in ("occluded", "distractor") else 0)
                self.assertEqual(stats["hits"] + stats["near_misses"] + stats["far_misses"],
                                 stats["visible"])
                self.assertLessEqual(stats["hit_pct"], stats["speed_only_ceiling_pct"])
                if scene == "approach":
                    self.assertLess(stats["speed_only_ceiling_pct"], 100)


if __name__ == "__main__":
    unittest.main()
