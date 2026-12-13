# Does the current photo own the AF overlay on both sides of Swipe Compare?

Local question draft. No issue filed.

At [332209d8](https://github.com/harrymings/NFView/commit/332209d8bdc03e64fa86305ed67d57761ce2e012), I followed the selected key through [details](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/hooks/useStudioState.ts#L77-L110) and [the viewport](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L678-L752). The reference image A is clipped to the left side of the comparison, but the later sibling SVG reads all its boxes from B's details. Is B intended as a fixed guide even on top of A?

A test pair from [raw.pixls.us](https://raw.pixls.us/) uses two CC0 Z5II 1:1 records. Both have orientation 1, 4032 × 4032 embedded JPEGs and AFInfo2 0402 bitmaps.

1. Pin [7744](https://raw.pixls.us/getfile.php/7744/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) as A. Its 35 points include G10 and G11 but no M row.
2. Select [7740](https://raw.pixls.us/getfile.php/7740/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) as B. Its 39 points include M10 and M11 but no G row. Wait for both images and B's details. Enable the recorded AF overlay.
3. Try a centered split with the image centered, then move the divider past the image's right edge. At 1600 × 1172 CSS pixels, fit, no pan, side panels closed, filmstrip on, I calculate an image spanning x = 296 to 1304. The divider at 97% is at 1552. I would expect all 39 paths to still come from B even though only A's image is visible. At 50%, both M10 and M11 should lie entirely on A's side.
4. Swap A and B. The exclusive points on the left should reverse.

I ran the pinned Python AF functions with metadata supplied directly and checked the frontend calculation by reading source. I have no application screenshot. This concerns overlay ownership only. If it is intentional, would a label naming the overlay source help? If the intent is per-image overlays, clipping each set to its own side would make that distinction explicit.

[Arithmetic illustration without photos](swipe.html) · [Coordinates](layers.csv) · [Split cases](swipe.csv) · [Record hashes](../../../af-lab/examples/z5/fixtures.json)
