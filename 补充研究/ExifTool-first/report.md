# Nikon 0x0056 skips five burst fields when the packed start word has a zero low byte

I can reproduce this with ExifTool 13.68 on Windows, PowerShell 7.7.0, Perl 5.40.5. The attached `burst56.t` creates nine little-endian TIFF inputs in memory. From an ExifTool source directory I ran

```text
perl -Ilib /path/to/burst56.t
```

All nine inputs parse without warnings. Assertions 6, 12, 14 and 16 fail because all five burst fields are absent. With folder 100, slot 1, start type 0 and shot number 5, start image numbers 7 and 9 work. Number 8 produces no fields. Its four bytes at offset 4 are `00 01 20 03`. Changing only the type to 2 makes number 8 work.

A public example is [raw.pixls.us 6885, Nikon Z f](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF), SHA-256 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15`. On a local copy saved as `6885.NEF`, I ran

```powershell
perl ./exiftool -config '' -T -n -BurstStartSlotNumber -BurstStartFolderNumber -BurstStartImageNumber -BurstStartImageType -BurstShotNumber ./6885.NEF
```

The stock output is five dashes. With `Format => 'int32u',` added just to `BurstFlag` in a local copy, I get `1 100 40 0 1`, consistent with the packed fields. The type code describes the recorded start, even though the example file itself is an NEF.

The [hidden flag](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12309-L12356) appears to use the [one-byte default](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9953-L9959). This flag controls four start fields packed into the 32-bit word at offset 4, plus a separate shot number stored at offset 8. I get the same four failing assertions on all 18 tags from 13.51 through 13.68. With that one change in each isolated copy, all 18 assertions pass, including the empty controls. The stock 13.68 test suite also passed before and after the change (612 tests, regression run separately).

In a separate 13.68 check I enumerated start numbers 1–9999 for slot values 1 and 2 and type values 0 and 2. All 2,498 omissions were type 0 with the number divisible by eight. The modified reader returned all five expected values for each of the 39,996 synthetic records. Eight empty controls remained empty.

Would checking the whole word be appropriate for the supported 0x0056 layouts? I tested reading only. I haven’t established how common this is in camera output.
