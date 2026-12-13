# Reproducing deterministic one-code changes in 14-bit lossless Nikon NEF

Local research note for decoder maintainers. No submission has been made.

**Question.** Should `analyze --raw-pixel` preserve the original predictor values on the Nikon `0x4630` identity-table path, or should the dithered values be documented and separately selectable? Is there an existing mode for preserving all integer samples? No change to compressed images with a nonlinear curve is proposed.

## Reproduce on one CC0 file

1. Use the [raw.pixls.us Z5II DX sample 7746](https://raw.pixls.us/getfile.php/7746/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%283%3A2%29.NEF). Verify the file digest against [the archive](https://raw.pixls.us/json/getrepository.php?set=all) and the command below. Local name `7746.NEF`. The archive URL contains “8bit”. Use the digest, the 4000×2672 mosaic and the actual main SubIFD's 14-bit field to identify this input. No photo is included.
2. Tested with [dnglab v0.8.0](https://github.com/dnglab/dnglab/releases/tag/v0.8.0), [rawpy 0.28.0](https://pypi.org/project/rawpy/0.28.0/) using LibRaw 0.22.2, Python 3.13.7 and NumPy 2.5.1 on Windows x64. The release ZIP `dnglab-win-x64_v0.8.0.zip` has SHA-256 `d3add6b71568bf5f7938468b0b40a0ee1eaec01e0057fe78dcc453188010be9a`. Use a clean local environment. The supplied [checker](../../afnight/raw_dither.py) performs no network operations. Pass the path to the trusted executable. It reads a hash-checked file, compares unscaled 16-bit mosaics at the same coordinates, and predicts all differences. No orientation change, clipping to photographic white, black subtraction, or demosaicing.

~~~powershell
python -B raw_dither.py 7746.NEF --dnglab ./dnglab.exe --expected-sha256 ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8
~~~

Expected `pixels=10688000`, `equal=2671874`, `one_lower=8016126`, `other=0`, `minimum=0`, `maximum=1`, `remaining=0` and `wrong_seed_errors=4006195`. The sign is LibRaw minus dnglab. The last control flips the low bit of the starting state and leaves all source pixels unchanged.

## Attribution and scope

[Fornax already describes this behavior](https://github.com/Glatzel/fornax/blob/30d9629226c7030eeb4176515c2a817ed0e9a127/docs/reference/decoders/reference/nikon-nef.md#L192-L203). Our contribution is a coordinate-level prediction with a wrong-state control, plus tests of whether a row statistic changes materially.

- [NEF identity table, state initialization and per-sample call](https://github.com/dnglab/dnglab/blob/v0.8.0/rawler/src/decoders/nef.rs#L627-L690). [Lookup construction](https://github.com/dnglab/dnglab/blob/v0.8.0/rawler/src/bits.rs#L215-L227) and [dithering step](https://github.com/dnglab/dnglab/blob/v0.8.0/rawler/src/bits.rs#L247-L254). See also [LibRaw's curve handling and sample output](https://github.com/LibRaw/LibRaw/blob/0.22.2/src/decoders/decoders_dcraw.cpp#L840-L944).
- For interior 14-bit values and the identity table, the output is one code lower whenever the state modulo 2048 is below 1536. Endpoints 0 and 16383 remain unchanged. The initial state comes from the first 24 compressed-strip bits, MSB first. In raster order this bounded recurrence admits the equivalent modular update `s' = 15700 s mod (15700 × 65536 − 1)`. The checker uses modular block stepping and does not fit any parameter.
- The [prediction table](prediction.csv) covers eleven available 14-bit files. Numerical findings are restricted to these inputs and versions. Seven numeric filenames refer to CC0 samples and four other identifiers refer to separately sourced review images. Images, original headers, executable code from the decoders and camera identifiers are excluded. The [sensitivity table](decoder_change.csv) reports the locked horizontal residual contrast under both readers. For Z5II, the largest absolute change here was 0.222 percentage points. Image equality and stability of this statistic are different tests.
