"""Read-only reproduction of option-dependent FocusDistance formatting in fixed ExifTool releases.

The small, standalone probe.pl is sufficient for a single version. This optional
standard-library runner pairs each stock CLI with its own library, then compares
the printed value against the API for CC0 file 6885. No network or shell calls.
"""
import argparse
import csv
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ASSETS = HERE if (HERE / "probe.pl").is_file() else HERE.parent / "examples/infinity"
SAMPLE_SHA256 = "83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15"
VERSIONS_SHA256 = "4a4697c44006f5f273c6c321dcc89c5e70adc1214510d299a547be460c242a94"
# Option list, corresponding API Unknown and PrintConv settings.
MODES = [
    ((), 0, 1), (("-u",), 1, 1), (("-U",), 2, 1),
    (("-n",), 0, 0), (("-u", "-n"), 1, 0), (("-U", "-n"), 2, 0),
    (("-api", "Unknown=1"), 1, 1), (("-u", "-e"), 1, 1),
    (("-u", "--FocusStepsFromInfinity"), 1, 1),
]


def releases():
    raw = (ASSETS / "versions.csv").read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != VERSIONS_SHA256:
        raise ValueError("Unexpected release manifest")
    return list(csv.DictReader(raw.decode("utf-8").splitlines()))


def check_installation(meta, versions, scripts):
    name = "Image-ExifTool-" + meta["version"]
    cli = scripts / name / "exiftool"
    lib = versions / name / "lib"
    # The CLI prepends a sibling lib directory before applying Perl's -I path.
    sibling = cli.parent / "lib"
    if sibling.exists() and sibling.resolve() != lib.resolve():
        raise ValueError("CLI has its own different library")
    for file, key in ((cli, "cli_sha256"), (lib / "Image/ExifTool.pm", "module_sha256"),
                      (lib / "Image/ExifTool/Nikon.pm", "nikon_sha256")):
        if sha256(file.read_bytes()).hexdigest() != meta[key]:
            raise ValueError(f"Unexpected {name} {key}")
    return cli, lib


def execute(lib, script, sample, *options):
    # Keep paths relative on Windows to avoid passing a non-ASCII root to Perl.
    cwd = sample.parent
    cmd = ["perl", "-I" + os.path.relpath(lib, cwd), os.path.relpath(script, cwd),
           *options, sample.name]
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, check=True, timeout=60,
                          env={**os.environ, "LC_ALL": "C"})
    if proc.stderr:
        raise ValueError("Unexpected Perl diagnostic")
    return proc.stdout.decode("utf-8")


def cli_row(version, output, mode):
    flags, unknown, convert = mode
    row, = json.loads(output)
    if "ExifTool:Warning" in row or "ExifTool:Error" in row:
        raise ValueError("Unexpected diagnostic")
    if float(row["ExifTool:ExifToolVersion"]["val"]) != float(version):
        raise ValueError("ExifTool version mismatch")
    for name, tag_id in (("FocusDistance", 78), ("LensPositionAbsolute", 90),
                         ("LensDataVersion", 0)):
        if row["Nikon:" + name]["id"] != tag_id:
            raise ValueError("Unexpected tag source")
    if row["Nikon:LensDataVersion"]["val"] != "0802":
        raise ValueError("Unexpected LensData version")
    step = row.get("Nikon:FocusStepsFromInfinity")
    if step and step["id"] != 88:
        raise ValueError("Unexpected step source")
    return dict(version=version, options=" ".join(flags) or "default",
                unknown=unknown, print_conv=convert,
                distance=row["Nikon:FocusDistance"]["val"],
                position=row["Nikon:LensPositionAbsolute"]["val"],
                steps="" if step is None else step["val"])


def compare(cli, api):
    rows = {(r["version"], int(r["unknown"]), int(r["print_conv"])): r
            for r in api if r["input"] == "6885"}
    for r in cli:
        p = rows[r["version"], int(r["unknown"]), int(r["print_conv"])]
        if int(r["print_conv"]):
            same = r["distance"] == p["selected"]
        else:
            same = math.isclose(float(r["distance"]), float(p["selected"]), rel_tol=1e-12)
        # Excluding a tag from CLI output does not imply that RawConv was skipped.
        expected = "" if "--FocusStepsFromInfinity" in r["options"] else p["steps"]
        if not same or str(r["position"]) != p["position"] or str(r["steps"]) != expected:
            raise ValueError("CLI and API mismatch")


def matrix(versions, scripts, sample):
    if sample.stat().st_size != 31109991 or sha256(sample.read_bytes()).hexdigest() != SAMPLE_SHA256:
        raise ValueError("Expected raw.pixls.us 6885, full-file SHA-256 mismatch")
    cli_rows, api_rows = [], []
    for meta in releases():
        version = meta["version"]
        cli, lib = check_installation(meta, versions, scripts)
        text = execute(lib, ASSETS / "probe.pl", sample)
        probe = list(csv.DictReader(text.splitlines()))
        if len(probe) != 18 or any(r["version"] != version for r in probe):
            raise ValueError("Unexpected API probe")
        api_rows.extend(probe)
        for mode in MODES:
            result = execute(lib, cli, sample, "-config", "", "-j", "-a", "-G1", "-D", *mode[0],
                             "-Nikon:FocusDistance", "-Nikon:LensPositionAbsolute",
                             "-Nikon:FocusStepsFromInfinity", "-Nikon:LensDataVersion",
                             "-Warning", "-Error", "-ExifToolVersion")
            cli_rows.append(cli_row(version, result, mode))
    compare(cli_rows, api_rows)
    return cli_rows, api_rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--versions", type=Path, required=True,
                   help="Parent of the five Image-ExifTool-VERSION directories")
    p.add_argument("--scripts-dir", type=Path, help="Optional separate parent for the five CLI scripts")
    p.add_argument("--sample", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Use a new output directory")
    cli, api = matrix(args.versions, args.scripts_dir or args.versions, args.sample)
    args.out.mkdir(parents=True)
    for name, rows in (("cli.csv", cli), ("api.csv", api)):
        with (args.out / name).open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"Verified {len(cli)} CLI and {len(api)} API rows.")


if __name__ == "__main__":
    main()
