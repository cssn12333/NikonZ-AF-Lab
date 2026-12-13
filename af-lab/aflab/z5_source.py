"""Read only the Z5II records used in this small, fixed CC0 corpus."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess

IDS = (7735, 7736, 7737, 7738, 7740, 7741, 7742, 7743, 7744, 7745, 7746)
MAX_HEADER = 1 << 20


def _field(buf: bytes, tag: int, kind: int, size: int | None = None, *, ifd: int | None = None) -> bytes:
    """Return one value from a little-endian IFD, never follow subchains."""
    if buf[:4] != b"II*\x00" or len(buf) < 8:
        raise ValueError("Expected a little-endian TIFF header")
    offset = int.from_bytes(buf[4:8], "little") if ifd is None else ifd
    n = int.from_bytes(buf[offset:offset+2], "little")
    if offset < 8 or offset + 2 + n * 12 > len(buf):
        raise ValueError("Incomplete IFD")
    for i in range(n):
        pos = offset + 2 + i * 12
        key, typ, count, ref = struct.unpack_from("<HHII", buf, pos)
        if key != tag:
            continue
        length = count * {2: 1, 3: 2, 4: 4, 7: 1}[kind]
        start = pos + 8 if length <= 4 else ref
        if typ != kind or (size is not None and size != length) or start + length > len(buf):
            raise ValueError(f"Invalid or incomplete tag 0x{tag:04x}")
        return buf[start:start+length]
    raise ValueError(f"Missing tag 0x{tag:04x}")


def read_header(path: Path) -> dict:
    """Walk TIFF -> ExifIFD -> Nikon Type 3 -> AFInfo2. No marker scanning."""
    with path.open("rb") as fh:
        data = fh.read(MAX_HEADER)
    model = _field(data, 0x110, 2).rstrip(b"\0 ")
    if model != b"NIKON Z5_2":
        raise ValueError("Expected NIKON Z5_2")
    orient = int.from_bytes(_field(data, 0x112, 3, 2), "little")
    exif_offset = _field(data, 0x8769, 4, 4)
    # ExifIFD uses offsets relative to the original TIFF header.
    maker = _field(data, 0x927C, 7, ifd=int.from_bytes(exif_offset, "little"))
    if not maker.startswith(b"Nikon\0\2") or len(maker) < 18:
        raise ValueError("Expected Nikon Type 3 MakerNote")
    nikon = maker[10:]
    af = _field(nikon, 0x00B7, 7, 80)
    crop = struct.unpack("<7H", _field(nikon, 0x001B, 3, 14))
    return {
        "orientation": orient,
        "crop_hi_speed": list(crop),
        "focus_mode": _field(nikon, 7, 2).rstrip(b"\0 ").decode("ascii"),
        "af_info2_hex": af.hex(),
        "af_info2_sha256": sha256(af).hexdigest(),
    }


def exiftool_results(folder: Path, executable: Path) -> dict[int, dict]:
    """Ask the local tool for a fixed allow-list. Do not read project/user configs."""
    command = [str(executable.resolve())]
    if executable.suffix.lower() != ".exe":
        command.insert(0, "perl")
    tags = (
        "ExifToolVersion Model FirmwareVersion LensModel LensFirmwareVersion "
        "LensDataVersion FocalLength# NEFCompression Orientation# CropHiSpeed# "
        "FocusMode AFInfo2Version AFCoordinatesAvailable# AFPointsUsed "
        "FocusResult# AFAreaMode# AFDetectionMethod# LensPositionAbsolute FocusDistance#"
    ).split()
    args = [*command, "-config", "", "-j", "-q", *("-" + t for t in tags)]
    env = dict(os.environ, LC_ALL="C", LC_CTYPE="C")
    result = subprocess.run(
        [*args, *(f"{i}.NEF" for i in IDS)], cwd=folder,
        env=env, capture_output=True, timeout=60, check=True,
    )
    records = json.loads(result.stdout)
    return {int(Path(row.pop("SourceFile")).stem): row for row in records}


def verify_headers(cases: list[dict], folder: Path, executable: Path | None) -> None:
    external = exiftool_results(folder, executable) if executable else None
    for case in cases:
        i = case["id"]
        for key, value in read_header(folder / f"{i}.NEF").items():
            if case[key] != value:
                raise ValueError(f"{i} differs in {key}")
        if external is not None:
            for key, value in case["reference"].items():
                if external[i].get(key) != value:
                    raise ValueError(f"{i} differs from reference ExifTool output: {key}")
