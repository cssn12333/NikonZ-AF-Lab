# Nikon 0x0056 skips valid burst fields when the low byte of the packed start word is zero

Local draft for review. No issue or patch has been submitted.

ExifTool 13.68 omits BurstStartSlotNumber, BurstStartFolderNumber, BurstStartImageNumber, BurstStartImageType and BurstShotNumber on two Nikon Z5II captures in a [public gallery](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html). The [ordinary JPEG](https://www.dkamera.de/media/testberichte/nikon/z5ii/6_beispielaufnahmen/bilder/1_jpg/04.jpg) has packed start 0x03202200 and ordinal 1. The [paired JPEG](https://www.dkamera.de/media/testberichte/nikon/z5ii/6_beispielaufnahmen/bilder/3_raw_jpg/jpg/04.jpg) and [NEF](https://www.dkamera.de/media/testberichte/nikon/z5ii/6_beispielaufnahmen/bilder/4_real_raw/04.NEF?download) have 0x03204d00 and ordinal 5. Decoding the documented masks gives folder 100 and start numbers 272 and 616. The type stored in both start words is JPEG. I checked all three complete files.

## Two CC0 originals

Both full NEF files from [raw.pixls.us](https://raw.pixls.us/) reproduced the omission. The type code in the packed start word is 0 even though the containers are NEF. These were selected as counterexamples, not as a prevalence sample.

- [Nikon Zf 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF), 01.00.h0. Slot 1, folder 100, start 40, ordinal 1. No warnings. SHA-256 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15`.
- [Nikon Z9 5147](https://raw.pixls.us/getfile.php/5147/nice/Nikon%20-%20Z%209%20-%208bit%208bit%20compressed%20%283%3A2%29.NEF), 01.00.k0. Slot 1, folder 100, start 16, ordinal 3. An unrelated minor AutoCaptureOffset warning appears with both readers. SHA-256 `e113deb305d84153b26251ce259d1f839be1f36b048cbe83a4548cbda806c0f5`.

## Quick test in a Perl source tree

Download the standalone [burst56.t](burst56.t), then run `perl -Ilib /path/to/burst56.t` from the top of an ExifTool source tree. It uses Test::More and the [in-memory ImageInfo API](https://metacpan.org/pod/Image::ExifTool#ImageInfo). The test constructs minimal TIFF headers with a single Nikon MakerNote. Each test case checks parsing and the five numeric fields. No image files, third-party fixtures, Python or writes are required.

In [four verified CPAN releases](versions.json) (13.55, 13.65, 13.66 and 13.68) the unmodified reader failed tests 6, 12, 14 and 16. All 18 checks passed in each corresponding local copy with only the format declaration added. Version 13.50 did not define BurstStartImageNumber. On separate clean copies of the CPAN 13.68 distribution, `prove -Ilib t` passed all 612 upstream tests in 116 files before and after the change. The proposed regression file was run separately.

## Reproduction without camera files

Save [burst56.py](../../afnight/burst56.py). It only needs Python 3.13, Pillow and an ExifTool executable or Perl entry point. From the folder containing the script run the following with an appropriate path.

~~~text
python burst56.py --exiftool /path/to/exiftool --out repro --keep
exiftool -config "" -T -FileName -BurstStartImageNumber -BurstShotNumber repro/fixtures/kind0-slot1-0007.jpg repro/fixtures/kind0-slot1-0008.jpg repro/fixtures/kind0-slot1-0009.jpg
~~~

Expected start values are 7, 8 and 9 with ordinal 5 in each case. Only the middle file has no burst fields. All three files contain an artificial little-endian Nikon Type 3 MakerNote with a 16-byte 0100 block. No serial, image or other data from the gallery is needed.

## Candidate explanation

In [Nikon.pm](https://github.com/exiftool/exiftool/blob/3d7a0538324e9b04aa8930201b007009491321d2/lib/Image/ExifTool/Nikon.pm#L12310-L12356), the hidden BurstFlag at offset 4 appears to use the default int8u format. The address fields use int32u at that offset. For a JPEG start the first byte in a little-endian record is zero whenever the start image number is divisible by eight.

Adding `Format => 'int32u',` to the hidden BurstFlag entry in a separate local copy recovered all five fields on all five real files. See the [one-line candidate patch](presence.patch). In 273 generated cases, the 22 missing JPEG-start cases recovered, 250 other populated cases remained correct and one empty control stayed empty. Both slots were tested. This is a proposed read-path fix. I have not checked every model or write path. Would a four-byte presence test be appropriate across the supported 0x0056 layouts?
