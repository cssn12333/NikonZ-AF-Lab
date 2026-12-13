# Question about the Nikon Z 6 PDAF row origin and a Z5II observation

Unsent draft for RawTherapee maintainers. No profile change proposed.

What was the reference image origin for the [Z 6 offset of 32](https://github.com/RawTherapee/RawTherapee/commit/26f8cde2f5e61bdc65e71bfe4e9a2fe816b94f97)? Was that number chosen to center a correction over several affected rows? I would like to compare it with a blue-site pattern in three Nikon Z5II lossless NEFs without assuming a physical PDAF pixel map.

## Why the distinction matters

In [camconst.json](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2127-L2132) the Z 6 pattern is [0, 12] with an offset of 32. With a common uncropped RGGB origin, zero-based row 32 contains R and G1. The blue sites on rows 31 and 33 belong to different modulo-12 classes, 7 and 9.

The [line noise row blender](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L134-L162) gives all three rows full weight. In the interior, offsets 32, 33 and 34 would all give class 9 full weight. The [separate bright-outlier scan](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L261-L296) visits each center and its immediate neighbors. A visit does not guarantee a pixel will be changed. I checked these row selections with isolated C++ logic and a [Python enumeration](../../afnight/row_coords.py). I have not run a RawTherapee before/after image comparison.

## Public inputs

All four files below are [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) entries in the [raw.pixls.us catalog](https://raw.pixls.us/json/getrepository.php?set=all). The Z 6 is a separate comparator. The archive URLs have generated format labels. Use the file digest and NEF metadata to identify the input. No preview or HE file is used.

| File | Full-file SHA-256 | Mosaic W × H | Blue residual decrease at class 9 vs class 7 |
|---|---|---:|---:|
| [Z5II 7745, FX](https://raw.pixls.us/getfile.php/7745/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%283%3A2%29.NEF) | `387d613e1f81e43a704bc349d7c64ef297880a8f306b001baf8be39856c532de` | 6064 × 4040 | 26.98% |
| [Z5II 7744, square](https://raw.pixls.us/getfile.php/7744/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) | `133d8a624f2d39769dec3cb9e7b9ae81971ae8787b5e8d0675bc6ecd27ddef4b` | 4048 × 4040 | 26.74% |
| [Z5II 7746, DX](https://raw.pixls.us/getfile.php/7746/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%283%3A2%29.NEF) | `ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8` | 4000 × 2672 | 27.02% |
| [Z 6 3582](https://raw.pixls.us/getfile.php/3582/nice/Nikon%20-%20Z%206%20-%2014bit%2014bit%20lossless%20compressed%20%283%3A2%29.NEF) | `c079345fc93f53a4f0d322f8ddaae505f920c36015f25b58befccaa61db1af31` | 6064 × 4040 | 20.97% |

## How I counted

1. I used rawpy 0.28.0, LibRaw 0.22.2 and NumPy 2.5.1. All arrays passed checks for zero top/left margins, an RGBG descriptor and the index pattern [[0,1],[3,2]]. Use `raw_image` without rotation, scaling or demosaicing. For the blue plane `raw_image[1::2,1::2]`, row k has mosaic coordinate y = 2k + 1. Add 0 for 7745 and 7744, 684 for 7746. The DX offset is divisible by 12, so these files cannot distinguish a global origin from a file-relative one.
2. I used the absolute horizontal second difference at blue sites, `abs(2*B - left - right)`, with signed arithmetic and a one-sample lag in the blue plane. Only complete 48 × 48 blue tiles inside a 24-sample margin were used. Center and both neighbors must exceed black + 32 and be below 0.95 × white. In these decodes black was 1008 and white 16383.
3. Within each tile, split the samples by mosaic y modulo 12. Require at least 192 valid samples per class and a median of the six class medians of at least 2. Let m9 and m7 be the medians in classes 9 and 7. The table reports `100 * (1 - exp(mean(log((m9 + .5)/(m7 + .5)))))` over retained tiles. This comparison of two rows with equal nominal weights is post hoc. The [original metric](phases.csv) compared each class to the other five. Class 9 was selected on the FX frame and kept fixed for the two other Z5II crops.

The effect concerns a local residual in recorded mosaic values. It does not establish a visible artifact, a physical mask position or a benefit from filtering. In particular the three Z5II files belong to one archive set.

Could you confirm the intended coordinate origin after [RAW loading and cropping](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimage.cc#L1388-L1396)? Would a test with independent flat/dark frames and unfiltered shadow crops be useful before considering any Z5II-specific correction?
