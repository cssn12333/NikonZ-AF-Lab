# Feature request draft · Nikon Z5II and Z50II AFInfo2 0402 in Exiv2

Unsent. This is about decoding existing metadata. It does not request a change to focus behavior or image rendering.

## Observation

Using the official [Exiv2 v0.28.9 Windows x64 build](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9), I get a single `Exif.Nikon3.AFInfo2` value with all 80 bytes intact and no `Exif.NikonAf2.*` breakdown for each of 26 files with version 0402. The files include 17 Z5II files (13 bitmaps, four rectangles) and nine Z50II files (rectangles only). A D750 version 0100 control exposes 13 named fields. These are file counts, including one Z5II RAW/JPEG pair. The files are listed with full hashes in [sources.csv](sources.csv), without redistributing photos. [real.csv](real.csv) records the readout.

For a small check use CC0 files [7740](https://raw.pixls.us/getfile.php/7740/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF), [7762](https://raw.pixls.us/getfile.php/7762/nice/Nikon%20-%20Z50_2%20-%208bit%20compressed%20%283:2%29.NEF) and [898](https://raw.pixls.us/getfile.php/898/nice/Nikon%20-%20D750%20-%2014bit%2014bit%20compressed%20%28Lossless%29%20%283%3A2%29.NEF), renamed to the numbers used here.

~~~text
exiv2 -PEkycv -g Nikon3.AFInfo2 -g NikonAf2 7740.NEF 7762.NEF 898.NEF
exiftool -config "" -Model -AFInfo2Version -AFAreaMode# -AFCoordinatesAvailable# -AFPointsUsed -AFImageWidth -AFImageHeight -AFAreaXPosition -AFAreaYPosition -AFAreaWidth -AFAreaHeight -FocusResult# 7740.NEF 7762.NEF 898.NEF
~~~

The Z5II file has 39 set bits including M12. The Z50II example has image size 5568 × 3712, center (2789, 1868) and size 280 × 280. Both have result code 1. These are stored field values. No assumption about final overlay, selected eye, or sharpness is needed.

## Why the body matters

The [selector](https://github.com/Exiv2/exiv2/blob/v0.28.9/src/makernote_int.cpp#L912-L913) and [array descriptions](https://github.com/Exiv2/exiv2/blob/v0.28.9/src/tiffimage_int.cpp#L342-L400) support older layouts. In this sample, treating offset 7 as an older primary point would instead return the coordinate-availability flag. See [ExifTool's separate masks](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4923-L5070).

Two generated JPEGs, `Z5_2_twin.jpg` and `Z50_2_twin.jpg`, have identical 80-byte blocks with one bit set at index 22 from byte 10, least significant bit first. ExifTool 13.68 labels it A23 on the Z5II and B2 on the Z50II. This cross-body bitmap comparison is **synthetic**. My nine real Z50II files all carry coordinates. Separately, synthetic cases hold the same rectangle while varying the result flag. Keep these outputs independent and do not infer a primary point from an unverified word. Unknown body/layout combinations should retain access to the original bytes.

## No-photo reproduction

Use Python 3.13 with Pillow, the two tools above, and Perl if using the ExifTool script. From the small standalone packet run the following with your own executable paths and a new output folder. The generator is [afcompat.py](../../afnight/afcompat.py). In the combined package use `python -B -m afnight.afcompat` from night-lab instead of the script name.

~~~powershell
python -B afcompat.py --exiv2 C:\tools\exiv2.exe --exiftool C:\tools\exiftool.exe --out checks --save-fixtures
~~~

The 545 generated files consist of all 299 + 231 one-hot cases, a cross-body pair, 12 direct records, and an old-layout control. Compare [synthetic.csv](synthetic.csv). Only neutral 16 × 16 pixels are stored, independent of the AF coordinate grid. The program checks for the recorded **baseline**. It will stop on changed output, including newly added subfields. It is a readout test, not a proposed library patch. No write-back or round-trip through editing software was evaluated.
