# Nikon MakerNotes 0x0056, two CC0 files for reviewing the offset-12 label

Unsent technical note. The observations below use unmodified ExifTool 13.68. I am not proposing a new name or write behavior for this byte.

## Minimal reproduction

- [Z 9, archive 5147](https://raw.pixls.us/getfile.php/5147/nice/Nikon%20-%20Z%209%20-%208bit%208bit%20compressed%20%283%3A2%29.NEF) · full-file SHA-256 `e113deb305d84153b26251ce259d1f839be1f36b048cbe83a4548cbda806c0f5`
- [Z f, archive 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF) · full-file SHA-256 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15`

Both original files were checked against the [raw.pixls.us catalog](https://raw.pixls.us/json/getrepository.php?set=all). Save them under their numeric IDs and run the following read-only command.

```text
exiftool -G1 -s -Model -FirmwareVersion -FocusMode -ShutterMode -VibrationReduction -ShootingMode -PixelShiftActive -PixelShiftShooting -FileNumber -BurstStartImageNumber -BurstShotNumber 5147.NEF 6885.NEF
```

ExifTool reports PixelShiftActive = Yes for both. The byte at zero-based offset 12 is 1 in each 16-byte descriptor. File 5147 may also produce a minor warning about AutoCaptureOffset.

1. The [Nikon USA Z f announcement](https://www.nikonusa.com/press-room/z-f-wwa) in September 2023 describes the Z f as Nikon’s first pixel-shift camera. The Z 9 file is listed in the archive as of 2022-02-05, with firmware recorded as 01.00.k0.
2. The [Z f manual](https://onlinemanual.nikonimglib.com/zf/en/psm_pixel_shift_shooting_150.html) specifies electronic shutter, AF-S when autofocus is used, and no vibration reduction during pixel shift. File 6885 records mechanical shutter, AF-C and VR on.

The [Nikon.pm implementation](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12299-L12363) labels this byte across models. In 41 available descriptors from six models it matched the presence of a packed burst start and bit 0 of ShootingMode in all cases. That correlation does not identify a replacement meaning. These archive samples show only one value per model and contain no independently confirmed positive pixel-shift sequence. It would be useful to compare an ordinary burst and a confirmed pixel-shift sequence on the same body and firmware, especially on the Z 8 generation mentioned in the source comment.

## Separate regression for the burst presence check

The same two files also exercise the independent offset-4 condition. In both, the first byte is zero and the packed 32-bit field is nonzero. The decoded starts and ordinals are 16 and 3 for 5147, 40 and 1 for 6885. The formula start + ordinal − 1 matches the recorded file numbers 18 and 40. Both start type codes are zero despite these samples being NEF files. No assumption about a physical JPEG companion is needed.

These two observations call for separate checks. Testing the packed start field would address omitted burst metadata without settling the interpretation of byte 12.
