"""Run both synthetic tests against a local ExifTool version and a one-line temporary override."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2]
SOURCE = LAB / "补充研究" / "Burst56-history"
TAP = LAB / "night-lab/examples/burst56/burst56.t"
TARGET = "Image/ExifTool/Nikon.pm"
ANCHOR = b"        Name => 'BurstFlag',\n"
ADDITION = b"        Format => 'int32u',\n"
FIELDS = "empty jpg7 jpg8 jpg9 nef8 jpg272 jpg616 jpg8b empty2 jpg2048 jpg2055".split()


def rows(name):
    with (SOURCE / name).open(encoding="utf8") as stream:
        return {r["version"]: r for r in csv.DictReader(stream)}


def sha(content):
    return hashlib.sha256(content).hexdigest()


def run(source, variant, script, v, scratch):
    # Load a temporary Nikon.pm before the untouched original directory.
    paths = [scratch, source] if variant == "trial" else [source]
    options = ["-I" + str(p) for p in paths + [HERE]]
    cmd = ["perl", *options, "-MPathsProbe", str(script)]
    if script != TAP:
        cmd.append(v)
    env = {**os.environ, "PERL5OPT":"", "PERL5LIB":"", "PERLLIB":"", "LC_ALL":"C"}
    proc = subprocess.run(cmd, env=env, cwd=scratch, capture_output=True, timeout=30)
    loaded = set()
    diagnostics = []
    for line in proc.stderr.decode("utf8").splitlines():
        if line.startswith("TRIAL\t"):
            _, name, actual = line.split("\t")
            base = scratch if variant == "trial" and name == TARGET else source
            assert Path(actual).resolve() == (base / name).resolve(), name
            loaded.add(name)
        else:
            diagnostics.append(line)
    assert {"Image/ExifTool.pm", TARGET} <= loaded
    return proc.returncode, proc.stdout.decode("ascii").splitlines(), diagnostics


def verify(source, v, stock, expected):
    raw = (source / TARGET).read_bytes()
    assert sha(raw) == stock["nikon_sha256"] == expected["original_nikon_sha256"]
    assert sha((source / "Image/ExifTool.pm").read_bytes()) == stock["exiftool_sha256"]
    assert raw.count(ANCHOR) == 1
    trial = raw.replace(ANCHOR, ANCHOR + ADDITION)
    assert sha(trial) == expected["trial_nikon_sha256"]
    with TemporaryDirectory(prefix="nikon-burst-") as tmp:
        scratch = Path(tmp)
        overlay = scratch / TARGET
        overlay.parent.mkdir(parents=True)
        overlay.write_bytes(trial)
        for variant in ("original", "trial"):
            code, lines, diagnostics = run(source, variant, TAP, v, scratch)
            checks = re.findall(r"^(ok|not ok) (\d+) - ", "\n".join(lines), re.M)
            assert [int(i) for _, i in checks] == list(range(1,19)) and "1..18" in lines
            assert "# Image::ExifTool " + v in diagnostics
            failed = [int(i) for status, i in checks if status == "not ok"]
            assert failed == ([6,12,14,16] if variant == "original" else [])
            assert code == len(failed) == int(expected[variant+"_tap_exit"])
            assert 18 - len(failed) == int(expected[variant+"_tap_pass"])
            code, lines, diagnostics = run(source, variant, HERE / "stand.pl", v, scratch)
            assert code == 0 and not diagnostics and len(lines) == len(FIELDS)
            correct = 0
            for field, line in zip(FIELDS, lines):
                name, group, *values = line.split("\t")
                assert name == field and group == "-" and len(values) == 5
                value = "-" if values == ["-"]*5 else "/".join(values)
                goal = expected["trial_"+field]
                assert value == (stock[field] if variant == "original" else goal)
                correct += value == goal
            assert correct == int(expected[variant+"_case_pass"])
        assert (source / TARGET).read_bytes() == raw
    print(v, "original 14/18 and 6/11, trial 18/18 and 11/11", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    versions, trials = rows("versions.csv"), rows("trial.csv")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Trusted ExifTool source root, or directory of <version>/lib trees")
    parser.add_argument("--version", choices=list(trials), help="Test one release at directory/lib")
    args = parser.parse_args()
    for v in ([args.version] if args.version else list(trials)):
        root = args.directory if args.version else args.directory / v
        verify((root / "lib").resolve(), v, versions[v], trials[v])
