"""Shared CLI and integrity checks. No model code and no archive extraction."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

if not __debug__:
    raise RuntimeError("Do not use -O. These audit programs use assertions.")

LAB = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser(description="Verify against the pinned Hermes 2009 inputs.")
parser.add_argument("source", type=Path, help="Directory containing metadata.json and the original trajectory ZIP")
parser.add_argument("output", type=Path, help="New, separate directory for the resulting aggregate checks")
args = parser.parse_args()
SOURCE = args.source.resolve()
OUT = args.output.resolve()
ARCHIVE = SOURCE / "2009unidirectional_open_trajectories_txt.zip"
METADATA = SOURCE / "2009unidirectional_open_metadata.json"
if not METADATA.is_file():
    METADATA = SOURCE / "metadata.json"
for path, expected in (
    (METADATA, "34b4992ff11c631da957ff97215b1247912d2cbeb98097c325c7e8124a09b781"),
    (ARCHIVE, "dd57948f026440d1c0f0aa947e7ec474861c6a549d235d394fa1a6d8deb05a31"),
):
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Missing or unexpected file: {path.name}")
OUT.mkdir(exist_ok=False, parents=True)

def member(name, expected):
    with ZipFile(ARCHIVE) as z:
        data = z.read(name + ".txt")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Trajectory digest differs")
    return data
