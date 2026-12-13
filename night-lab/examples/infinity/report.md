# Does Nikon FocusDistance intentionally change with -u?

Draft for ExifTool maintainers, prepared 2026-12-13. Unsent.

I get `26002 m` and `Inf` for the same Nikon FocusDistance tag when I toggle extraction of unknown tags. Could you confirm whether this dependence is intended? If so, a note next to LensData0800 FocusDistance would help people comparing output from different invocations.

## Minimal reproduction

Use one unmodified [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) file from [raw.pixls.us, entry 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF). Save it locally as `6885.NEF`. The [archive index](https://raw.pixls.us/json/getrepository.php?set=all) gives the whole-file SHA-256. This report includes no photo or camera identifiers.

- 31,109,991 bytes
- SHA-256 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15`

From the root of an unpacked stock Perl distribution, with the sample in the current directory, run these read-only commands. They disable user configuration and request one tag.

~~~powershell
perl exiftool -config '' -s3 -Nikon:FocusDistance 6885.NEF
perl exiftool -config '' -s3 -u -Nikon:FocusDistance 6885.NEF
perl exiftool -config '' -s3 -n -Nikon:FocusDistance 6885.NEF
perl exiftool -config '' -s3 -u -n -Nikon:FocusDistance 6885.NEF
~~~

The four lines of output on 13.68 are

~~~text
26002 m
Inf
26002.1112170994
26002.1112170994
~~~

## Controls

On CPAN releases 13.50, 13.55, 13.65, 13.66 and 13.68, the same results were obtained with an expanded field list including tag IDs. All returned Nikon FocusDistance at decimal ID 78, LensDataVersion 0802 and LensPositionAbsolute 18. The [CLI table](cli.csv) records nine invocations per version. The [API table](api.csv) contains six reads of the sample and twelve table-only controls per version. [Version manifest](versions.csv) includes archive URLs, SHA-256 values and source revisions.

| Additional CLI options | FocusDistance | FocusStepsFromInfinity |
|---|---|---|
| none | 26002 m | absent |
| `-u`, `-U`, `-api Unknown=1` or `-u -e` | Inf | 0 |
| `-u --FocusStepsFromInfinity` | Inf | excluded |
| `-n` | 26002.1112170994 | absent |
| `-u -n` or `-U -n` | 26002.1112170994 | 0 |

In particular, hiding the helper from output leaves the change in effect. Disabling Composite tags also leaves it in effect. The Perl API reproduces the CLI result with `Unknown` equal to 0, 1 or 2 and `PrintConv` equal to 1 or 0. A fresh object is used for every read.

## Where it happens

1. The [tag-name documentation](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/TagNames.pod#L31-L36) describes the question mark on [FocusStepsFromInfinity?](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/TagNames.pod#L17230-L17236). Extraction of that field is opt-in. The public FocusDistance field has no such marker.
2. With ordinary reading options, [GetTagInfo](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9237-L9245) and the [binary-data reader](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9985-L10009) skip unknown entries at level 0. At level 1 the named entry at offset 0x58 becomes available. Its [RawConv](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5943-L5949) stores the step value.
3. [FocusDistance at 0x4e](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5925-L5935) tests that state in PrintConv. A defined zero selects `Inf`. Without that state it formats the converted number. For 6885, Perl Raw is 255.99609375 after RawConv, corresponding to code 65535. ValueConv is `2^((Raw − 80)/12)` and stays the same in all reads.

## Table-only reproduction without a photograph

Place [probe.pl](probe.pl) next to the Perl entry point. Run `perl -Ilib probe.pl`. To include the CC0 sample, run `perl -Ilib probe.pl 6885.NEF`. The second form verifies the sample with Digest::SHA. The first uses internal tag-table APIs and generates no files.

The probe passes a synthetic 108-byte buffer directly to LensData0800. It fixes the distance code at 20480 and position at 1234. Under `Unknown=1` or 2, changing only offset 0x58 from 0 to 1 changes FocusDistance from `Inf` to `1.00 m`. This holds at both width values tested, 0 and 8. With `Unknown=0`, all four combinations print `1.00 m`. The artificial cases isolate the formatter and make no claim about physically attainable lens states.

I can verify the dependency and the unchanged numeric conversion. I have no independent measurement of subject distance, and the published tag list does not establish which presentation should be canonical for these inputs. If consistent display across extraction levels is desired, should the helper be consulted internally regardless of visibility, or should the public tag always display its numeric conversion? No source changes are proposed here.
