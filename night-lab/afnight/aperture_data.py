"""Audit the two FNumber fields in the fixed three-manifest cohort, offline.

The default mode uses redacted tables only. Full replay reads hash-checked
local prefixes with Perl and stock ExifTool 13.68. No writes to source files.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess

from . import cohort, lens_extract as lens

BASE = lens.EXAMPLES / "aperture-data"
COHORT_HASH = "68a57d810120cb052858c9e59ea9fd58c93d0d880d5be48ce58fd51182d76dd5"
RECORD_HASH = "978157209ad046d426eb5c1a6e0bc7df61bd965ccaed74639afdb7830ad03f6a"
PM = {"Nikon.pm": lens.NIKON_PM,
      "Exif.pm": "0ec2b1b90823485f01c1655c6e2ffb5c86cb078a72dd5e671b72270dc09915b7"}
Z5II = cohort.Z5.decode("ascii")
SETTING = ("model body_fw lens lens_id lens_fw layout mm mode program exposure_mode "
           "f_number").split()
CONTROL = "seconds iso_tag distance_code steps position crop_code compression_code".split()
RECORD = ["collection", "file", *SETTING, "spec_wide", "spec_tele", "q36", "q38",
          "delta_code", *CONTROL]
TAGS = {key: tag for key, tag in lens.TAGS.items()
        if key[1] in ("Model", "LensModel", "FocalLength", "FocusMode", "FirmwareVersion",
                      "LensDataVersion", "LensID", "LensFirmwareVersion", "FocusDistance",
                      "FocusStepsFromInfinity", "LensPositionAbsolute")}
TAGS.update({("ExifIFD", "FNumber"): 0x829d, ("ExifIFD", "ExposureProgram"): 0x8822,
             ("ExifIFD", "ExposureMode"): 0xa402, ("Nikon", "FNumber"): 0x38,
             ("Nikon", "MaxAperture"): 0x36})
# If any of the three missing fields appears here, require a fresh audit.
WANTED = sorted({name for _, name in TAGS} |
                {"AFAperture", "ApertureValue", "MaxApertureValue", "Error", "Warning"})


def f_value(code):
    """Independent arithmetic check of the conversion using exp and natural log."""
    if type(code) is not int or not 0 <= code <= 65535:
        raise ValueError("Expected uint16")
    return math.exp((code - 384) * math.log(2) / 384)


def code_for(f_number):
    # Leave this real-valued to avoid introducing a second rounding rule.
    return 384 * (1 + math.log2(float(f_number)))


def fields(entries, nef, expanded):
    result = {}
    for group, name, tag_id, value, shown, raw in entries:
        if (group, name) == ("ExifTool", "Warning"):
            if value in lens.MINOR or (nef and re.fullmatch(r"Bad (SubIFD[1-5]?|GPS) directory", value)):
                continue
            raise ValueError("Unexpected warning")
        key = group, name
        if key in result or key not in TAGS or str(TAGS[key]) != str(tag_id):
            raise ValueError("Unexpected or duplicate aperture audit field")
        result[key] = value, shown, raw
    if result.keys() != (TAGS.keys() if expanded else TAGS.keys()-lens.UNKNOWN):
        raise ValueError("Unexpected field set")
    return result


def check_value(entry):
    value, shown, raw = entry
    n = f_value(raw)
    if not (math.isclose(n, float(value), rel_tol=1e-12)
            and shown == f"{n:.1f}" and abs(code_for(n)-raw) < 1e-9):
        raise ValueError("Aperture conversion mismatch")
    return raw


def specification(data, pos, key, missing=()):
    """Read four unsigned rationals. Reject duplicate tags and unexpected APEX fields."""
    count, = struct.unpack_from("<H", data, pos)
    entries = [struct.unpack_from("<HHII", data, pos+2+12*i) for i in range(count)]
    match = [(t, n, addr) for tag, t, n, addr in entries if tag == key]
    if len(match) != 1 or match[0][:2] != (5, 4) or any(e[0] in missing for e in entries):
        raise ValueError("Unexpected lens specification or APEX field")
    pairs = struct.unpack_from("<8I", data, match[0][2])
    if not all(pairs):
        raise ValueError("Missing lens specification")
    return tuple(Fraction(a, b) for a, b in zip(pairs[::2], pairs[1::2]))


def direct(tiff, archive):
    pos = int.from_bytes(lens.read_ifd(tiff, lens.ifd0(tiff), 0x8769, 4, 1), "little")
    maker = lens.read_ifd(tiff, pos, 0x927c, 7)[10:]
    spec = specification(tiff, pos, 0xa432, (0x9202, 0x9205))
    if spec != specification(maker, lens.ifd0(maker), 0x84):
        raise ValueError("Lens ranges differ")

    def short(tag):
        return int.from_bytes(lens.read_ifd(tiff, pos, tag, 3, 1), "little")

    controls = {}
    if archive and lens.read_ifd(tiff, lens.ifd0(tiff), 0x110, 2).rstrip(b" \0") == cohort.Z5:
        root = lens.ifd0(maker)
        crop = lens.read_ifd(maker, root, 0x1b, 3, 7)
        compression = lens.read_ifd(maker, root, 0x51, 7, 24)
        controls.update(crop_code=int.from_bytes(crop[:2], "little"),
                        compression_code=int.from_bytes(compression[10:12], "little"))
    return dict(spec_wide=spec[2], spec_tele=spec[3], mm=cohort.rational(tiff, pos, 0x920a),
                f_number=cohort.rational(tiff, pos, 0x829d), program=short(0x8822),
                exposure_mode=short(0xa402), seconds=str(cohort.rational(tiff, pos, 0x829a)),
                iso_tag=short(0x8827), **controls)


# A separate, read-only observer at the boundary between decryption and tag
# lookup. Keep just the version and five integers. Decryption itself is shared.
OBSERVE = r"""
use strict;
use warnings;
use JSON::PP qw(encode_json);
BEGIN { $Image::ExifTool::configFile = ''; }
use Image::ExifTool;
die 'Expected ExifTool 13.68' unless $Image::ExifTool::VERSION eq '13.68';
my @observed;
{
    package Observe;
    our @ISA = qw(Image::ExifTool);
    sub ProcessBinaryData {
        my ($self, $dir, $table) = @_;
        no warnings 'once';  # the one fully qualified package table below
        if ($table == \%Image::ExifTool::Nikon::LensData0800) {
            die 'layout' unless $dir->{DirLen} == 108;
            my $ref = $dir->{DataPt};
            my $data = substr($$ref, $dir->{DirStart}, 108);
            die 'unexpected legacy fields' if substr($data, 4, 16) ne "\0" x 16;
            push @observed, [unpack('a4 @54 v2 @78 v @88 C @90 l<', $data)];
        }
        return $self->SUPER::ProcessBinaryData($dir, $table);
    }
}
binmode STDIN;
binmode STDOUT;
while (read(STDIN, my $size, 4) == 4) {
    my $len = unpack('V', $size);
    read(STDIN, my $data, $len) == $len or die 'short input';
    @observed = ();
    my $et = Observe->new;
    $et->Options(Composite => 0);
    $et->ExtractInfo(\$data) or die 'bad file';
    die 'missing or duplicate' unless @observed == 1;
    print encode_json($observed[0]), "\n";
}
"""


def decode(d, layout, ordinary, expanded, unpacked):
    lens.compare_modes(expanded, ordinary)

    def val(name, group="Nikon"):
        return expanded[group, name][0]

    for key, name in (("f_number", "FNumber"), ("mm", "FocalLength"),
                      ("program", "ExposureProgram"), ("exposure_mode", "ExposureMode")):
        if Fraction(str(val(name, "ExifIFD"))) != d[key]:
            raise ValueError("ExifIFD differs from direct TIFF reading")
    q36 = check_value(expanded["Nikon", "MaxAperture"])
    q38 = check_value(expanded["Nikon", "FNumber"])
    number, _, raw = expanded["Nikon", "FocusDistance"]
    distance = lens.distance_code(raw, number)
    steps, position = val("FocusStepsFromInfinity"), val("LensPositionAbsolute")
    if (layout != val("LensDataVersion")
            or unpacked != [layout, q36, q38, distance, steps, position]):
        raise ValueError("Decrypted bytes disagree with tag decoding")
    # All rationals here have short exact decimal forms. Keep seconds as a fraction.
    result = {k: str(v) for k, v in d.items()}
    for key in ("f_number", "mm", "spec_wide", "spec_tele"):
        result[key] = f"{float(d[key]):g}"
        if Fraction(result[key]) != d[key]:
            raise ValueError("Lossy decimal conversion")
    return dict(result, model=val("Model", "IFD0"), body_fw=val("FirmwareVersion"),
                lens=val("LensModel", "ExifIFD"), lens_id=str(val("LensID")),
                lens_fw=expanded["Nikon", "LensFirmwareVersion"][1], layout=layout,
                mode=val("FocusMode").strip(), q36=str(q36), q38=str(q38),
                distance_code=str(distance), steps=str(steps), position=str(position),
                delta_code=f"{q38-code_for(d['f_number']):.6f}")


def reference():
    data = cohort.check_examples()["exposures.csv"]
    if sha256(data.encode()).hexdigest() != COHORT_HASH:
        raise ValueError("Unexpected cohort")
    return list(csv.DictReader(data.splitlines()))


def rebuild(directories, tool):
    if cohort.render(*cohort.rebuild(directories)) != cohort.check_examples():
        raise ValueError("Exposure reconciliation changed")
    lib = tool.resolve(strict=True).parent / "lib"
    for name, expected in PM.items():
        source = (lib / "Image/ExifTool" / name).read_bytes().replace(b"\r\n", b"\n")
        if sha256(source).hexdigest() != expected:
            raise ValueError("Unexpected ExifTool package")

    payload, checks = bytearray(), {}
    for token, entry in cohort.carriers():
        group, name = token
        data = cohort.verified_prefix(directories[group] / name, entry)
        tiff, layout = lens.tiff_and_version(data, name.endswith(".jpg"))
        checks[token] = direct(tiff, group == "shift"), layout
        payload.extend(struct.pack("<I", len(tiff)))
        payload.extend(tiff)

    def run(script, *args):
        proc = subprocess.run(["perl", "-I.", "-e", script, *args], cwd=lib,
                              env={**os.environ, "LC_ALL": "C"}, input=payload,
                              check=True, capture_output=True, timeout=180)
        if proc.stderr:
            raise ValueError("Unexpected ExifTool diagnostic")
        return [json.loads(line) for line in proc.stdout.splitlines()]

    plain = run(lens.PERL, "0", *WANTED)
    expanded = run(lens.PERL, "1", *WANTED)
    decoded = {}
    for token, basic, extra, raw in zip(checks, plain, expanded, run(OBSERVE), strict=True):
        nef = token[1].lower().endswith(".nef")
        decoded[token] = decode(*checks[token], fields(basic, nef, False),
                                fields(extra, nef, True), raw)
    rows = []
    for ref in reference():
        group, name = ref["collection"], ref["file"]
        record = decoded[group, name]
        if ref["partner"] and record != decoded[group, ref["partner"]]:
            raise ValueError("Paired records differ")
        if group != "shift" or record["model"] != Z5II:
            record.update(dict.fromkeys(CONTROL, ""))
        rows.append(dict(collection=group, file=name, **record))
    return rows


def counts(rows):
    """Near a shot or a clipped shot is a numerical comparison, not a physical label."""
    groups = Counter(n=len(rows))
    for r in rows:
        a, b = int(r["q36"]), int(r["q38"])
        shot = code_for(r["f_number"])
        groups.update(same_max=b == a, below_q36=b < a, exact1344=b == 1344,
                      exact1412=b == 1412, shot_max16=abs(shot-a) <= 16,
                      low16=b < shot-16, high16=b > shot+16)
        for tol in (16, 32):
            groups[f"near{tol}"] += abs(b-shot) <= tol
            for cap in (1344, 1412):
                groups[f"cap{cap}_{tol}"] += abs(b-max(a, min(shot, cap))) <= tol
    return dict(groups)


def group_rows(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in keys)].append(row)
    return sorted(groups.items())


def summaries(rows):
    z = [r for r in rows if r["model"] == Z5II]
    zoom = [r for r in rows if r["lens"] == lens.LENS]
    high = [r for r in z if float(r["f_number"]) > 5.6]
    groups = [("all", rows), ("z5ii", z), ("z5ii.gt56", high),
              ("z5ii.le56", [r for r in z if float(r["f_number"]) <= 5.6]),
              ("zoom", zoom), ("zoom.other", [r for r in zoom if r["model"] != Z5II]),
              ("zoom.other.gt56", [r for r in zoom if r["model"] != Z5II
                                   and float(r["f_number"]) > 5.6])]
    for part, subset, fields_ in (("z5ii", z, ["mode", "program", "lens_id"]),
                                  ("z5ii.gt56", high, ["mode", "program"]),
                                  ("zoom", zoom, ["model"])):
        for key in fields_:
            for (val,), members in group_rows(subset, [key]):
                groups.append((f"{part}.{key}={val}", members))

    settings = []
    for key, sub in group_rows(z, SETTING):
        freq = Counter(int(r["q38"]) for r in sub)
        dist = " ".join(f"{k}x{v}" for k, v in sorted(freq.items()))
        settings.append(dict(zip(SETTING, key), n=len(sub), n_codes=len(freq),
                             all1344=int(set(freq) == {1344}), q38_counts=dist))

    codes = []
    parts = {"all": rows, "z5ii": z, "zoom": zoom}
    for q in sorted({int(r[key]) for r in rows for key in ("q36", "q38")}):
        freq = {f"{name}_{field}": sum(int(r[field]) == q for r in part)
                for name, part in parts.items() for field in ("q36", "q38")}
        codes.append(dict(code=q, converted=f"{f_value(q):.9f}", **freq))

    fixed = [r for r in z if r["spec_wide"] == r["spec_tele"]]
    stopped = [s for s in settings if float(s["f_number"]) > 5.6]
    omit_mode = [k for k in SETTING if k != "mode"]
    mode_groups = group_rows(z, omit_mode)
    mixed = [sub for _, sub in mode_groups if len({r["mode"] for r in sub}) > 1]
    report = dict(z5ii_settings=len(settings),
                  z5ii_gt56_settings=len(stopped),
                  z5ii_gt56_settings_all1344=sum(s["all1344"] for s in stopped),
                  z5ii_settings_without_mode=len(mode_groups),
                  z5ii_settings_mixed_modes=len(mixed),
                  z5ii_repeated_settings=sum(s["n"] > 1 for s in settings),
                  z5ii_multiple_codes=sum(s["n_codes"] > 1 for s in settings),
                  z5ii_fixed_spec=len(fixed),
                  z5ii_max_near_spec16=sum(abs(int(r["q36"])-code_for(r["spec_wide"])) <= 16
                                            for r in fixed),
                  z5ii_matching_max_and_shot16=sum(
                      r["q36"] == r["q38"] and abs(code_for(r["f_number"])-int(r["q36"])) <= 16
                      for r in z),
                  z5ii_cc0=sum(bool(r["seconds"]) for r in z),
                  by_layout=dict(Counter(r["layout"] for r in rows)))
    return [dict(group=name, **counts(sub)) for name, sub in groups], settings, codes, report


def render(rows):
    for r, ref in zip(rows, reference(), strict=True):
        if (any(r[k] != ref[k] for k in ("collection", "file"))
                or (r["model"] == Z5II) != bool(int(ref["is_z5ii"]))
                or (ref["mode"] and ref["mode"] != r["mode"])):
            raise ValueError("Cohort identity or AF mode mismatch")
        keep = r["model"] == Z5II and r["collection"] == "shift"
        if any(bool(r[k]) != keep for k in CONTROL):
            raise ValueError("Unexpected control field coverage")
        if r["delta_code"] != f"{int(r['q38'])-code_for(r['f_number']):.6f}":
            raise ValueError("Invalid shot difference")
    stats, settings, codes, report = summaries(rows)
    output = {}
    for name, data in (("records", rows), ("groups", stats), ("settings", settings), ("codes", codes)):
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=RECORD if name == "records" else list(data[0]),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
        output[name+".csv"] = stream.getvalue()
    report.update(exiftool_13_68_sha256_lf=PM, cohort_sha256_lf=COHORT_HASH,
                  table_sha256_lf={k: sha256(v.encode()).hexdigest() for k, v in output.items()})
    output["summary.json"] = json.dumps(report, sort_keys=True, indent=2)+"\n"
    return output


def check_examples():
    with (BASE / "records.csv").open(encoding="utf-8", newline="") as stream:
        output = render(list(csv.DictReader(stream)))
    if sha256(output["records.csv"].encode()).hexdigest() != RECORD_HASH:
        raise ValueError("Unexpected public record digest")
    if any((BASE / name).read_text("utf-8") != value for name, value in output.items()):
        raise ValueError("Inconsistent public aperture tables")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for group in cohort.GROUPS:
        parser.add_argument("--"+group+"-dir", type=Path)
    parser.add_argument("--exiftool", type=Path, help="stock 13.68 exiftool script next to lib/")
    parser.add_argument("--out", type=Path, help="new directory for full local replay")
    args = parser.parse_args()
    folders = {group: getattr(args, group+"_dir") for group in cohort.GROUPS}
    if args.out or args.exiftool or any(folders.values()):
        if not (all(folders.values()) and args.exiftool and args.out) or args.out.exists():
            parser.error("Supply three input directories, --exiftool and a new --out directory")
        output = render(rebuild(folders, args.exiftool))
        args.out.mkdir(parents=True)
        for name, text in output.items():
            (args.out / name).write_text(text, encoding="utf-8", newline="\n")
        print("Rebuilt from verified local prefixes.")
    else:
        output = check_examples()
        print("Recounted redacted data only. No image headers read.")
    print(output["summary.json"], end="")


if __name__ == "__main__":
    main()
