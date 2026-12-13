"""Read-only, bounded Nikon metadata checks. No mode is certified from metadata alone."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from . import gallery, shift


@dataclass(frozen=True)
class Header:
    model: str
    shift54: bytes | None
    burst56: bytes | None
    mode5e: bytes | None

    @property
    def mode(self):
        return self.mode5e[4] if self.mode5e else None

    @property
    def ordinal(self):
        return self.mode5e[5] if self.mode5e else None

    @property
    def tail(self):
        return self.burst56[12] if self.burst56 else None

    @property
    def joint(self):
        """Only the shared subset of two published source-file screens."""
        if self.mode is None or self.tail is None:
            return None
        return self.tail == 1 and self.mode in (1, 2, 3, 4)

    @property
    def fractions(self):
        if not self.shift54:
            return None
        return unpack_from("<iIiI", self.shift54, 4)


def read(data):
    if data[:2] == b"\xff\xd8":
        end = 4+int.from_bytes(data[4:6], "big")
        if data[2:4] != b"\xff\xe1" or data[6:12] != b"Exif\0\0" or end > len(data):
            raise ValueError("First APP1 must contain complete Exif")
        data = data[12:end]
    root = gallery.ifd0(data)
    model = gallery.read_ifd(data, root, 0x110, 2).strip(b" \0").decode("ascii")
    if not model.startswith("NIKON Z"):
        raise ValueError("Only Nikon Z supported")
    pos = int.from_bytes(gallery.read_ifd(data, root, 0x8769, 4, 1), "little")
    maker = gallery.read_ifd(data, pos, 0x927C, 7)
    if not maker.startswith(b"Nikon\0\x02"):
        raise ValueError("Missing Nikon Type 3")
    note = maker[10:]
    p = gallery.ifd0(note)
    if p < 8 or p+2 > len(note):
        raise ValueError("Nikon directory address")
    n, = unpack_from("<H", note, p)
    if p+6+12*n > len(note):
        raise ValueError("Incomplete Nikon directory")
    keys = {unpack_from("<H", note, p+2+12*i)[0] for i in range(n)}
    if 0x0E2D in keys:
        raise ValueError("Possible merged NEFX, expected source NEFs")

    def block(key, length):
        if key not in keys:
            return None
        value = gallery.read_ifd(note, p, key, 7, length)
        if value[:4] != b"0100":
            raise ValueError(f"Unexpected version at {key:#x}")
        return value
    return Header(model, block(0x54, 20), block(0x56, 16), block(0x5E, 28))


def stages(observations):
    counts = Counter()
    for r in observations:
        counts["total"] += 1
        counts["tail_1"] += r.tail == 1
        counts["tail_missing"] += r.tail is None
        counts["mode_missing"] += r.mode is None
        counts["mode_zero"] += r.mode == 0
        counts["mode_1_to_4"] += r.mode in (1, 2, 3, 4)
        counts["mode_other"] += r.mode is not None and r.mode > 4
        counts["zero_payload_5e"] += r.mode5e is not None and not any(r.mode5e[4:])
        counts["tail_1_mode_zero"] += r.tail == 1 and r.mode == 0
        counts["tail_1_mode_missing"] += r.tail == 1 and r.mode is None
        counts["joint"] += r.joint is True
        counts["indeterminate"] += r.joint is None
        pair = r.fractions
        counts["both_denominators_256"] += pair is not None and pair[1::2] == (256, 256)
        counts["nonzero_numerator"] += pair is not None and any(pair[::2])
    return dict(counts)


def trial(observations):
    """Evaluate one proposed complete group. Missing and inconsistent states are explicit."""
    if not observations:
        raise ValueError("No records")
    result = dict(summary=stages(observations), status="not_comparable")
    if len({o.model for o in observations}) > 1:
        result["status"] = "mixed_models"
        return result
    if any(o.joint is None for o in observations):
        return result
    if not all(o.joint for o in observations):
        result["status"] = "joint_condition_not_met"
        return result
    groups = {(o.mode, o.burst56[4:8]) for o in observations}
    if len(groups) != 1:
        result["status"] = "different_modes_or_start_words"
        return result
    mode, packed = next(iter(groups))
    descriptor = int.from_bytes(packed, "little")
    count = 2 << mode
    indexed = sorted((int.from_bytes(o.burst56[8:12], "little"), o.ordinal)
                     for o in observations)
    result.update(expected=count, mode=mode,
                  full_tail_one=all(o.burst56[12:] == b"\x01\0\0\0" for o in observations),
                  start_type_nef=(descriptor & 31) == 2)
    if not descriptor or [i for i, _ in indexed] != list(range(1, count+1)):
        result["status"] = "missing_start_or_incomplete_ordinals"
        return result
    linear = [i for i, _ in indexed]
    split = [i+12 if count == 8 and i > 4 else i for i in linear]
    places = [p for _, p in indexed]
    result.update(status="complete_indices_only", place_linear=places == linear,
                  place_split_pass=places == split)
    return result


def corpus(archive, media):
    cc0 = [read(data) for _, data in shift.local_headers(archive, shift.catalog(), fetch=False)]
    samples = {}
    for key, entry in gallery.load_index().items():
        with (media/key).open("rb") as f:
            data = f.read(int(entry["bytes"]))
        if sha256(data).hexdigest() != entry["prefix_sha256"]:
            raise ValueError("Gallery prefix digest mismatch")
        samples[key] = read(data)
    gallery_rows = []
    pairs = 0
    for key, obs in samples.items():
        if key.endswith(".jpg"):
            partner = gallery.pair_name(key)
            if partner:
                if obs != samples[partner]:
                    raise ValueError("Pair disagreement")
                pairs += 1
            gallery_rows.append(obs)
    if len(gallery_rows) != 119 or pairs != 35:
        raise ValueError("Carrier mismatch")
    combined = cc0+gallery_rows
    return dict(cc0=stages(cc0), media=stages(gallery_rows), total=stages(combined),
                paired_carriers=pairs, models={m: stages([r for r in combined if r.model == m])
                                               for m in sorted({r.model for r in combined})})


def read_trial(folder):
    files = [p for p in folder.iterdir() if p.suffix.lower() == ".nef"]
    if not 1 <= len(files) <= 32:
        raise ValueError("Use a single folder with one trial, 1 through 32 original NEFs")
    observations = []
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise ValueError("Only regular files")
        with path.open("rb") as f:
            prefix = f.read(1 << 20)
        if not prefix.startswith(b"II*\0"):
            raise ValueError("Expected a little-endian NEF header")
        observations.append(read(prefix))
    return trial(observations)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive-dir", type=Path, help="local 45 fixed CC0 NEF prefixes")
    p.add_argument("--media-dir", type=Path, help="local 154 fixed gallery prefixes")
    p.add_argument("--trial-dir", type=Path, help="one isolated set of 1–32 local NEFs")
    p.add_argument("--out", type=Path, help="new JSON file, no filenames or private identifiers")
    args = p.parse_args()
    if args.trial_dir:
        if args.archive_dir or args.media_dir:
            p.error("Use either a trial folder or the two fixed directories")
        report = read_trial(args.trial_dir)
    elif args.archive_dir and args.media_dir:
        report = corpus(args.archive_dir, args.media_dir)
    else:
        p.error("Supply --trial-dir or both --archive-dir and --media-dir")
    text = json.dumps(report, indent=2, sort_keys=True)+"\n"
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(text, end="")


if __name__ == "__main__":
    main()
