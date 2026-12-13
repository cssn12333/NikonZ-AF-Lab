# Extra AFInfo2 0402 checks for Exiv2 PR 9547

Unsent review note. Recheck [PR status](https://github.com/Exiv2/exiv2/pull/9547) before posting.

I compared [51d04e3a](https://github.com/Exiv2/exiv2/commit/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c) with its [parent](https://github.com/Exiv2/exiv2/commit/6c0f61e1289bbb7688379ed60f052459206638f8). The field split looks good on my sample. All 26 complete files with 80-byte AFInfo2 0402 blocks matched the original bytes. That includes 13 Nikon Z5II bitmaps, four Z5II rectangles and nine Z50II rectangles, counting a RAW/JPEG pair as two files. Both versions gave the same AF fields on a D750 0100 control. My local MinGW builds excluded XMP, so each complete file produced the two expected XMP warnings. I made no writes to these files.

On this exact revision, `-u -Pkv -g NikonAf24` also shows the 54 bytes at offsets 8–61 as `Exif.NikonAf24.0x0008`. I used the model and the subset starting at offset 10 to recover all 369 point labels from the 13 bitmaps, matching ExifTool 13.68. Those names came from a separate reader. I would not rely on the anonymous key staying stable.

I subsequently checked six more Z50II bitmap JPEGs and a separate rectangle control. All seven used area mode 197. The availability flag, rather than area mode alone, distinguished the representations in these samples. The 244 bitmap labels agreed with ExifTool under the 21-column interpretation. These files come from one [public gallery](https://www.optyczne.pl/509.10-Test_aparatu-Nikon_Z50_II_Zdj%C4%99cia_przyk%C5%82adowe.html).

Would a small test for **80-byte 0402 blocks with the availability flag cleared** be useful? Four cases below all use ASCII `0402`, byte 4 = 2 and byte 5 = 207. Offsets start at zero. Unspecified bytes are zero.

- Same bitmap bytes, two different `Exif.Image.Model` strings. Set byte 12 to 64 and byte 74 to 1. Leave byte 7 clear. There is no valid rectangle. A downstream decoder can distinguish `NIKON Z5_2` from `NIKON Z50_2` here. Bit 22 corresponds to A23 or B2 respectively under ExifTool’s naming rules. Point names are outside the scope of this PR.
- Two `NIKON Z50_2` cases with byte 7 set to 1. Store six MakerNote-order unsigned shorts at offset 62 with values 5568, 3712, 2661, 1597, 168, 218. Toggle byte 74 between 0 and 1 without changing the rectangle. The 0 case is synthetic.

I ran all four combinations of outer and MakerNote byte order per case. All 16 passed. In a separate write check, adding a 512-character Artist tag to 544 generated blank JPEGs preserved the full AF block in every case. I ran three selected upstream methods, not the entire upstream suite. I found no new defect in the tested path.

[Standalone synthetic check](review.py) · [Build and comparison notes](README.md)
