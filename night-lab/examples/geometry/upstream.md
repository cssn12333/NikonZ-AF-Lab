# Review request for Nikon Z5II multi-point boxes entirely outside a square image

Unsent draft. Static analysis of the Nikon extractor and public NEF metadata only. No digiKam or NX Studio GUI comparison has been made.

## Reproduction

Use the [CC0 NEF 7740 from raw.pixls.us](https://raw.pixls.us/getfile.php/7740/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF). The camera is NIKON Z5_2 with orientation 1 and a square crop. ExifTool 13.68 and an independent decode of the 80-byte AFInfo2 0402 block give 39 active points, including L10–L16 and M10–M13. The embedded JpgFromRaw measures 4032 × 4032. The RAW subimage is 4048 × 4040.

```text
exiftool -Model -Orientation# -AFInfo2Version -AFAreaMode -AFCoordinatesAvailable# -AFPointsUsed -CropHiSpeed# -CropArea# -SubIFD1:ImageWidth -SubIFD1:ImageHeight 7740.NEF
```

The [Nikon extraction path](https://invent.kde.org/graphics/digikam/-/blob/f0da8c84a1812e213d5850f8d4a530df0940de4c/core/libs/metadataengine/focuspoint/focuspoints_extractor_nikon.cpp#L93-151) and [FocusPoint geometry](https://invent.kde.org/graphics/digikam/-/blob/f0da8c84a1812e213d5850f8d4a530df0940de4c/core/libs/metadataengine/focuspoint/focuspoint.cpp#L131-175) match the corresponding files in v9.2.0.

For zero-based row r and extractor input height H, the normalized center is r/9.3 − 1/7. The normalized height is 1/9.3 − 30/H. Therefore the top edge is (r − 0.5)/9.3 − 1/7 + 15/H. With r = 12 for row M, the top exceeds 1.0937 even before the positive 15/H term. The entire box lies below the image for any valid H. For H = 4040 its top maps to y ≈ 4424.78 on the 4032-pixel preview. Row L is a useful control. Its center is outside but its top is at y ≈ 3991.23, so part of the box overlaps the image.

## Suggested regression check

1. Feed the unedited metadata for this file through the same Z5II multi-point branch. Record parsed labels and normalized rectangles before any subsequent transforms.
2. Check whether the final overlay reprojects these rectangles. If an on-screen reference is available, compare 7740 and [another square frame, 7744](https://raw.pixls.us/getfile.php/7744/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) using the same image boundaries and crop. For 7744 expect five row-L points and no row-M points in the bitmap.
3. Check the normalization separately in FX and DX. Only 135 of the full 299 candidate centers land inside the unit square. Nikon [specifies 299 auto-area points in FX photo mode](https://onlinemanual.nikonimglib.com/z5II/en/specifications_379.html). The specification alone does not establish the position of each encoded point.

Would a later rendering step compensate for the out-of-range boxes, or should the normalization for [the existing Z5II implementation](https://bugs.kde.org/show_bug.cgi?id=511622#c6) depend on the image area? No replacement constants are proposed. The evidence concerns AFPointsUsed only. It does not concern the direct-coordinate path or photograph sharpness.
