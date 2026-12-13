"""Recreate the 46 tables and catalog of NikonZ-AF-Data 5ed3225 offline."""

import argparse
import csv
import hashlib
import io
import re
from pathlib import Path

import model_tables
import tool_tables
import z5ii_tables
import z8_tables
from verify import audit, require

LAB = Path(__file__).resolve().parents[2]
CATALOG_SHA256 = "3026bb9087005d4652facd0c4e688f2a20019e5f4cff75e0c1dc6f88b2becfd6"
GUIDES = {
    "z8": "Z8.md",
    "z5ii": "Z5II.md",
    "optics": "METADATA.md",
    "tools": "METADATA.md",
    "motion": "MODELS.md",
    "model": "MODELS.md",
}


def encode(rows):
    """Match the data repository's UTF-8, LF and field order on every OS."""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def rebuild():
    files = {}
    catalog = []
    tables = {}

    def emit(name, title, category, rows, expected=None):
        require(re.fullmatch(r"[a-z0-9]+/[a-z0-9_-]+", name), name)
        require(name not in tables, f"duplicate table {name}")
        require(rows and (expected is None or len(rows) == expected), f"{name} count")
        fields = list(rows[0])
        require(all(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", k) for k in fields), name)
        for row in rows:
            require(list(row) == fields, f"{name} column order")
            for value in row.values():
                require(
                    re.fullmatch(
                        r"[a-zA-Z0-9_][a-zA-Z_0-9.:-]{0,55}|-?\d+(\.\d+)?([eE][+-]?\d+)?|",
                        str(value),
                    ),
                    f"{name} value outside the public table format",
                )
        path = f"data/{name}.csv"
        files[path] = encode(rows)
        tables[name] = list(csv.DictReader(io.StringIO(files[path].decode("utf-8"))))
        catalog.append(dict(
            path=path, title=title, category=category, rows=len(rows), columns=len(fields),
            guide=GUIDES[name.split("/")[0]], sha256=hashlib.sha256(files[path]).hexdigest(),
        ))

    for module in (z8_tables, z5ii_tables, tool_tables, model_tables):
        module.build(LAB, emit)
    audit(tables)
    files["catalog.csv"] = encode(catalog)
    return files


def compare(files, reference):
    """Compare each byte sequence with an independent reference checkout."""
    expected = {k for k in files if k.startswith("data/")}
    actual = {p.relative_to(reference).as_posix() for p in (reference / "data").rglob("*.csv")}
    changed = [
        key for key, raw in files.items()
        if not (reference / key).is_file() or (reference / key).read_bytes() != raw
    ]
    extras = sorted(actual - expected)
    require(not changed and not extras, f"missing or different: {changed}, extra: {extras}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Create a new output folder after all checks")
    parser.add_argument("--against", type=Path, help="Compare with a NikonZ-AF-Data checkout")
    args = parser.parse_args()
    files = rebuild()
    if args.against is not None:
        compare(files, args.against)
        print("Reference match: 46 data tables and catalog.csv, byte for byte.")
    digest = hashlib.sha256(files["catalog.csv"]).hexdigest()
    require(digest == CATALOG_SHA256, f"catalog mismatch: {digest}")
    print(f"PASS: 46 tables, 1862 data rows. catalog.csv SHA-256 {digest}")
    if args.out is not None:
        # mkdir fails for existing paths. Leave source files and reference data untouched.
        args.out.mkdir(exist_ok=False)
        for rel, raw in files.items():
            path = args.out / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(raw)
        print("Wrote CSV files to", args.out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        raise SystemExit(f"Build failed: {exc}") from exc
