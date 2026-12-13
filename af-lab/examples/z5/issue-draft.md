# Review request for Nikon Z5II multi-point placement across FX, DX and square crops

Draft for digiKam maintainers. This has not been sent. The results below come from reading source and projecting recorded point IDs. I have not verified the final GUI overlay against a camera or NX Studio.

I am following up on [KDE #511622, comment 6](https://bugs.kde.org/show_bug.cgi?id=511622#c6) with a small set of CC0 corner cases. Could a maintainer check which coordinate space the Z5II multi-point path expects in each crop mode?

The attached `fixtures.json` includes 11 original 80-byte AFInfo2 records, per-record checksums, ExifTool 13.68 outputs, original file URLs, and archive-provided full-file hashes. The [raw.pixls.us](https://raw.pixls.us/) files use the NIKON Z5_2 model string, AF-A, Auto area, orientation 1, AFInfo2 0402 and AFCoordinatesAvailable 0. All 287 active-point observations match ExifTool in an independent bitmap decode. This request concerns the grid path only.

## Reproduction

1. Obtain the complete [square 7740](https://raw.pixls.us/getfile.php/7740/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) from the archive. Check its `AFPointsUsed` list for M12. Its zero-based index is 287, byte 45 bit 7 of AFInfo2, with bit 0 as the least significant bit.
2. Using [the v9.2.0 Nikon extractor](https://invent.kde.org/graphics/digikam/-/blob/v9.2.0/core/libs/metadataengine/focuspoint/focuspoints_extractor_nikon.cpp#L93-151), the normalized y center for M12 is 12/9.3 − 1/7 ≈ 1.1475. The centers of 11 active L/M points in this file and 5 in 7744 fall below the frame by this calculation. A partially intersecting box can still be visible.
3. In the preview, enable Show Focus Points. Compare the rendered centers to NX Studio on the same unedited original. Record the exact application versions and visible image bounds. Verify whether any later transform changes the result.
4. Check the H8 point in FX 7745 and DX 7737 as controls. On Nikon's large output sizes the formula produces x ≈ 1471 px (FX) and 969 px (DX). A full-size [Focus Points mapping](https://github.com/FocusPointsLrC/Focus-Points/blob/v3.6/focuspoints.lrplugin/focus_points/nikon/nikon%20z5_2.txt) followed by subtraction of the recorded crop origin gives 2000 and 968 px respectively. The comparison assumes full-size input before the crop and does not establish a reference location.

Expected behavior is for the visible overlay to agree with camera playback for the same file after accounting for orientation and crop. I would appreciate help confirming that expectation and checking if the current normalization depends on the image area. No change to the constants is proposed without those checks.

The offline `map.html` visualizes three formulas. It shows no original photographs. Source samples were listed under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
