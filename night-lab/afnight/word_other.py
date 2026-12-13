"""Secondary comparison on previously indexed CC0 NEF prefixes. No new downloads."""
from collections import Counter
from . import gallery, shift

# ExifTool 13.68, AFInfo2V0400. These are Auto-area grids only.
LAYOUT = {"NIKON Z 8": (b"0400", 27, 15), "NIKON Z 9": (b"0400", 27, 15),
          "NIKON Z50_2": (b"0402", 21, 11), "NIKON Z6_3": (b"0401", 23, 13),
          "NIKON Z f": (b"0401", 23, 13)}


def inspect(model, af):
    version, w, h = LAYOUT[model]
    if len(af) != 80 or af[:4] != version or af[7] not in (0, 1):
        raise ValueError("Unexpected AF layout")
    word = int.from_bytes(af[8:10], "little")
    other = int.from_bytes(af[76:78], "little")
    bits = int.from_bytes(af[10:10+(w*h+7)//8], "little")
    if bits >> (w*h):
        raise ValueError("Nonzero padding")
    header = dict(mode_code=af[5], direct=bool(af[7]), words_equal=word == other,
                  two_zero=word == other == 0, set_bits=bits.bit_count())
    if af[7] or not bits:
        return header
    if af[5] not in (197, 207) or word >= w*h:
        raise ValueError("Inconsistent bitmap or word")
    x, y = word % w, word // w
    pts = {(i % w, i // w) for i in range(w*h) if bits & 1 << i}
    header.update(word_8=word, word_76=other, member=(x, y) in pts,
                  fit7=all(max(abs(a-x), abs(b-y)) <= 3 for a, b in pts))
    return header


def compare(folder, omit_ids):
    direct, all_zero, z8, earlier = Counter(), Counter(), {}, 0
    for key, d in shift.local_headers(folder, shift.catalog(), fetch=False):
        if key in omit_ids:
            continue
        root = gallery.ifd0(d)
        model = gallery.read_ifd(d, root, 0x110, 2).strip(b" \0").decode("ascii")
        exif = int.from_bytes(gallery.read_ifd(d, root, 0x8769, 4, 1), "little")
        maker = gallery.read_ifd(d, exif, 0x927C, 7)
        if not maker.startswith(b"Nikon\0\x02"):
            raise ValueError("Not a supported Nikon header")
        nikon = maker[10:]
        af = gallery.read_ifd(nikon, gallery.ifd0(nikon), 0xB7, 7)
        if len(af) == 60 and af[:4] in (b"0300", b"0301"):
            earlier += 1
            continue
        result = inspect(model, af)
        if result["direct"]:
            direct[model] += 1
            all_zero[model] += result["two_zero"] and not result["set_bits"]
        elif model == "NIKON Z 8":
            z8[str(key)] = result
        else:
            raise ValueError("Unexpected model in secondary comparison")
    return dict(direct=dict(direct), direct_zero=dict(all_zero), z8=z8, shorter_excluded=earlier)
