"""Read Nikon LensData fields from three fixed local collections. No network access."""
from collections import Counter
from hashlib import sha256
import csv
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess

from .gallery import ifd0, pair_name, read_ifd

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LENS = "NIKKOR Z 24-120mm f/4 S"
NIKON_PM = "1f3c4fcfb4898e331a113bb8a6b320c93e727a6b9572cdb6a367e648c7eb28ce"
INDEXES = {
    "gallery": ("gallery/headers.csv", "b54c8cee553946514f8e149a9468c0fa5d1c4fda409051f31ee15fa5d8f7de4f"),
    "shift": ("shift/catalog.csv", "7e12c93835737ee426ce752dd2d0140fd6f8685a748e0bf832eaf3d613b3cbd7"),
    "lens": ("lens/headers.csv", "2a061b1bf476bad38dfb9767187b62a40593ac48c72f196cd591786cc5578f1e"),
}
# Family 1, tag name, decimal tag ID. LensData offsets below are zero based.
TAGS = {
    ("IFD0", "Model"): 0x110,
    ("ExifIFD", "LensModel"): 0xa434,
    ("ExifIFD", "SubjectDistanceRange"): 0xa40c,
    ("ExifIFD", "FocalLength"): 0x920a,
    ("Nikon", "FocusMode"): 7,
    ("Nikon", "FirmwareVersion"): 4,
    ("Nikon", "LensDataVersion"): 0,
    ("Nikon", "LensID"): 0x30,
    ("Nikon", "LensFirmwareVersion"): 0x34,
    ("Nikon", "FocalLength"): 0x3c,
    ("Nikon", "FocusDistanceRangeWidth"): 0x4c,
    ("Nikon", "FocusDistance"): 0x4e,
    ("Nikon", "LensDriveEnd"): 0x56,
    ("Nikon", "FocusStepsFromInfinity"): 0x58,
    ("Nikon", "LensPositionAbsolute"): 0x5a,
    ("Nikon", "LensMountType"): 0x5f,
}
# Fail if a duplicate or other source appears in this fixed study.
WANTED = sorted({name for group, name in TAGS} |
                {"SubjectDistance", "ManualFocusDistance", "Warning", "Error"})
UNKNOWN = {("Nikon", k) for k in ("FocusDistanceRangeWidth", "LensDriveEnd", "FocusStepsFromInfinity")}
MINOR = {"[minor] Data too short for OrientationOffset",
         "[minor] Data too short for AutoCaptureOffset"}


def index(group):
    rel, digest = INDEXES[group]
    data = (EXAMPLES / rel).read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected {group} manifest")
    return {r.get("file") or r["archive_id"] + ".NEF": r
            for r in csv.DictReader(data.decode("utf-8-sig").splitlines())}


def tiff_and_version(data, jpeg):
    """Check the exact MakerNote envelope. Pass only TIFF bytes to ExifTool."""
    if jpeg:
        if data[:4] != b"\xff\xd8\xff\xe1" or data[6:12] != b"Exif\0\0":
            raise ValueError("Expected first APP1 Exif")
        end = 4 + int.from_bytes(data[4:6], "big")
        if end > len(data):
            raise ValueError("Truncated APP1")
        data = data[12:end]
    exif = int.from_bytes(read_ifd(data, ifd0(data), 0x8769, 4, 1), "little")
    note = read_ifd(data, exif, 0x927c, 7)
    if note[:10] != b"Nikon\0\x02\x11\0\0":
        raise ValueError("Unexpected MakerNote")
    maker = note[10:]
    block = read_ifd(maker, ifd0(maker), 0x98, 7, 108)
    if block[:4] not in (b"0800", b"0801", b"0802"):
        raise ValueError("Unexpected LensData layout")
    return data, block[:4].decode("ascii")


# The stock Perl API exposes Raw (after RawConv), ValueConv and PrintConv together.
# Read only hash-verified, length-prefixed TIFF buffers, never paths or commands.
PERL = r"""
use strict;
use warnings;
use JSON::PP qw(encode_json);
BEGIN { $Image::ExifTool::configFile = ''; }
use Image::ExifTool;
die "Expected ExifTool 13.68" unless $Image::ExifTool::VERSION eq '13.68';
binmode STDIN;
binmode STDOUT;
my $unknown = shift @ARGV;
my %allowed = map {$_ => 1} @ARGV;
while (read(STDIN, my $size, 4) == 4) {
    my $len = unpack('V', $size);
    read(STDIN, my $data, $len) == $len or die 'short input';
    my $et = Image::ExifTool->new;
    $et->Options(Unknown => $unknown, Duplicates => 1, Composite => 0);
    $et->ExtractInfo(\$data) or die 'bad file';
    my @tags;
    for my $key ($et->GetFoundTags()) {
        (my $name = $key) =~ s/ \(\d+\)$//;
        next unless $allowed{$name};
        push @tags, [scalar $et->GetGroup($key,1), $name, scalar $et->GetTagID($key),
                     map {scalar $et->GetValue($key,$_)} qw(ValueConv PrintConv Raw)];
    }
    print encode_json(\@tags), "\n";
}
"""


def read_perl(tool, payload, unknown):
    lib = tool.resolve(strict=True).parent / "lib"
    pm = lib / "Image/ExifTool/Nikon.pm"
    if sha256(pm.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != NIKON_PM:
        raise ValueError("Unexpected Nikon.pm")
    # Work from the library directory to avoid passing a Unicode path via Perl's argv.
    proc = subprocess.run(["perl", "-I.", "-e", PERL, str(int(unknown)), *WANTED], cwd=lib,
                          env={**os.environ, "LC_ALL": "C"}, input=payload,
                          check=True, capture_output=True, timeout=180)
    if proc.stderr:
        raise ValueError("Unexpected ExifTool diagnostic")
    return [json.loads(line) for line in proc.stdout.splitlines()]


def split_tags(fields, nef, warnings, unknown=True):
    found = {}
    for group, name, tag_id, number, printed, raw in fields:
        if group == "ExifTool" and name == "Warning":
            if number in MINOR or (nef and re.fullmatch(r"Bad (SubIFD[1-5]?|GPS) directory", number)):
                warnings[number] += 1
                continue
            raise ValueError("Unexpected metadata warning")
        key = group, name
        if key in found or key not in TAGS or str(TAGS[key]) != str(tag_id):
            raise ValueError(f"Unexpected or duplicate {group} {name} ID {tag_id}")
        found[key] = number, printed, raw
    expected = TAGS.keys() if unknown else TAGS.keys() - UNKNOWN
    if found.keys() != expected:
        raise ValueError(f"Unexpected field set {expected ^ found.keys()}")
    return found


def distance_code(raw, numeric):
    # For this ID, RawConv divides a little-endian unsigned short by 256.
    scaled = float(raw) * 256
    if not scaled.is_integer() or not 0 <= scaled <= 65535:
        raise ValueError("Invalid 0x4e value")
    if not math.isclose(2 ** ((scaled / 256 - 80) / 12), float(numeric), rel_tol=1e-12):
        raise ValueError("Distance conversion mismatch")
    return int(scaled)


def compare_modes(tags, basic):
    """Only PrintConv of FocusDistance may change among common fields."""
    distance_key = ("Nikon", "FocusDistance")
    for key, item in basic.items():
        if key == distance_key:
            if item[::2] != tags[key][::2]:
                raise ValueError("Distance raw or numeric values changed with -u")
        elif item != tags[key]:
            raise ValueError(f"{key} changed with -u")
    return basic[distance_key][1]


def decode(name, tags, version, default_display):
    def value(tag, group="Nikon"):
        return tags[group, tag][0]

    if value("LensDataVersion") != version:
        raise ValueError("LensData header differs from tool")
    distance, text, raw = tags["Nikon", "FocusDistance"]
    code = distance_code(raw, distance)
    steps = int(value("FocusStepsFromInfinity"))
    if (steps == 0) != (text == "Inf"):
        raise ValueError("Unexpected infinity display")
    fw, fw_text, _ = tags["Nikon", "LensFirmwareVersion"]
    if fw_text != f"{fw >> 8}.{fw >> 4 & 15}.{fw & 15}":
        raise ValueError("Lens firmware mismatch")
    return dict(file=name, model=value("Model", "IFD0"), body_fw=value("FirmwareVersion"),
                lens=value("LensModel", "ExifIFD"), lens_id=value("LensID"),
                lens_fw=fw_text, layout=version, mount=value("LensMountType"),
                exif_mm=value("FocalLength", "ExifIFD"), nikon_mm=value("FocalLength"),
                mode=value("FocusMode").strip(), distance_code=code,
                default_display=default_display, distance_display=text,
                steps=steps, width=value("FocusDistanceRangeWidth"), drive=value("LensDriveEnd"),
                position=value("LensPositionAbsolute"), subject_range=value("SubjectDistanceRange", "ExifIFD"))


def read_collection(group, directory, tool):
    payload = bytearray()
    versions = {}
    warnings = Counter()
    for name, meta in index(group).items():
        with (directory / name).open("rb") as stream:
            prefix = stream.read(int(meta["bytes"]))
        if sha256(prefix).hexdigest() != meta["prefix_sha256"]:
            raise ValueError(f"{name} prefix SHA-256 mismatch")
        tiff, versions[name] = tiff_and_version(prefix, name.lower().endswith(".jpg"))
        payload.extend(struct.pack("<I", len(tiff)))
        payload.extend(tiff)
    rows = {}
    ordinary = read_perl(tool, payload, False)
    expanded = read_perl(tool, payload, True)
    for name, fields, plain in zip(versions, expanded, ordinary, strict=True):
        nef = name.lower().endswith(".nef")
        tags = split_tags(fields, nef, warnings)
        basic = split_tags(plain, nef, Counter(), unknown=False)
        default = compare_modes(tags, basic)
        rows[name] = decode(name, tags, versions[name], default)
    paired = 0
    if group == "gallery":
        for name, row in rows.items():
            partner = pair_name(name) if name.endswith(".jpg") else None
            if partner:
                if rows[partner] != dict(row, file=partner):
                    raise ValueError("Gallery pair differs in a lens field")
                paired += 1
        if paired != 35:
            raise ValueError("Expected 35 JPEG/NEF pairs")
    counts = dict(headers=len(rows), paired=paired, warnings=dict(warnings),
                  focus_distance_0x4e=len(rows), additional_distance_sources=0,
                  layout=dict(Counter(r["layout"] for r in rows.values())),
                  target=sum(r["lens"] == LENS and r["lens_id"] == 31 for r in rows.values()),
                  subject_range_zero=sum(r["subject_range"] == 0 for r in rows.values()),
                  default_inf=sum(r["default_display"] == "Inf" for r in rows.values()),
                  changed_display=sum(r["default_display"] != r["distance_display"] for r in rows.values()),
                  printed_inf=sum(r["steps"] == 0 for r in rows.values()),
                  drive_inf=sum(r["drive"] == "Inf" for r in rows.values()))
    return list(rows.values()), counts

