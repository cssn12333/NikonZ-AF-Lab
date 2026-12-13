import csv
import math
import os
from pathlib import Path
import subprocess
import unittest

from afnight import infinity as experiment


def records(name):
    with (experiment.ASSETS / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


class InfinityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cli = records("cli.csv")
        cls.api = records("api.csv")
        cls.versions = [r["version"] for r in experiment.releases()]

    def test_matrix_completeness(self):
        self.assertEqual(self.versions, ["13.50", "13.55", "13.65", "13.66", "13.68"])
        self.assertEqual((len(self.cli), len(self.api)), (45, 90))
        for version in self.versions:
            actual = [(r["options"], int(r["unknown"]), int(r["print_conv"]))
                      for r in self.cli if r["version"] == version]
            self.assertEqual(actual, [(" ".join(flags) or "default", u, p)
                                      for flags, u, p in experiment.MODES])
            api = {(r["input"], int(r["unknown"]), int(r["print_conv"]))
                   for r in self.api if r["version"] == version}
            control = {(f"table_s{s}_w{w}", u, 1) for s in (0, 1) for w in (0, 8) for u in range(3)}
            self.assertEqual(api, control | {("6885", u, p) for u in range(3) for p in (0, 1)})
        experiment.compare(self.cli, self.api)

    def test_expected_sample_values(self):
        for r in self.api:
            if r["input"] != "6885":
                continue
            enabled = int(r["unknown"]) > 0
            self.assertEqual(float(r["raw"]) * 256, 65535)
            self.assertEqual(r["position"], "18")
            self.assertEqual(r["steps"], "0" if enabled else "")
            self.assertEqual(r["print_value"], "Inf" if enabled else "26002 m")
            self.assertTrue(math.isclose(float(r["value_conv"]),
                                         2 ** ((65535 / 256 - 80) / 12), rel_tol=1e-12))
            self.assertEqual(r["selected"], r["print_value" if r["print_conv"] == "1" else "value_conv"])

    def test_independent_width_and_step_controls(self):
        for r in self.api:
            if not r["input"].startswith("table_"):
                continue
            _, step, width = r["input"].split("_")
            enabled = int(r["unknown"]) > 0
            self.assertEqual((r["raw"], r["value_conv"], r["position"]), ("80", "1", "1234"))
            self.assertEqual(r["steps"], step[1:] if enabled else "")
            self.assertEqual(r["width"], width[1:] if enabled else "")
            self.assertEqual(r["selected"], "Inf" if enabled and step == "s0" else "1.00 m")
            drive = "Inf" if width == "w0" else "No"
            self.assertEqual(r["drive"], drive if enabled else "")

    def test_mismatch_is_detected(self):
        for change in (dict(position=0), dict(distance="Inf"), dict(steps="0")):
            with self.assertRaises(ValueError):
                experiment.compare([dict(self.cli[0], **change)], self.api)

    def test_refuses_wrong_sample_before_running_perl(self):
        with self.assertRaisesRegex(ValueError, "6885"):
            experiment.matrix(Path("not-used"), Path("not-used"), experiment.ASSETS / "cli.csv")

    def test_stock_probe_if_available(self):
        private = Path(__file__).resolve().parents[2] / "private"
        versions = private / "night/gallery/versions"
        scripts = private / "night/infinity"
        sample = private / "night/shift/full/6885.NEF"
        if not (versions.is_dir() and (scripts / "Image-ExifTool-13.68/exiftool").is_file()
                and sample.is_file()):
            self.skipTest("Stock distributions or local CC0 input unavailable")
        for meta in experiment.releases():
            version = meta["version"]
            with self.subTest(version=version):
                _, lib = experiment.check_installation(meta, versions, scripts)
                out = experiment.execute(lib, experiment.ASSETS / "probe.pl", sample)
                rows = list(csv.DictReader(out.splitlines()))
                self.assertEqual(rows, [r for r in self.api if r["version"] == version])
        # The controls should work without the file or a pre-existing loaded table.
        cmd = ["perl", "-I.", os.path.relpath(experiment.ASSETS / "probe.pl", lib)]
        p = subprocess.run(cmd, cwd=lib, env={**os.environ, "LC_ALL": "C"},
                           check=True, timeout=60, capture_output=True)
        self.assertFalse(p.stderr)
        self.assertEqual(list(csv.DictReader(p.stdout.decode().splitlines())),
                         [r for r in self.api if r["version"] == "13.68" and r["input"] != "6885"])


if __name__ == "__main__":
    unittest.main()
