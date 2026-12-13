# Could a medium Nikon JPEG trigger the centered-crop mapping in NFView?

Unsent question about [332209d8](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L280-L304), based on synthetic input. I’m trying to distinguish a full-field resize from a centered crop when only the AF canvas and preview dimensions are available.

For a `NIKON Z50_2` 0402 bitmap, mode 197, bit 54 corresponds to C13. The current grid puts its center at (3304, 998) on the 5568 × 3712 canvas. If the same field of view is sampled at [Nikon's medium size](https://onlinemanual.nikonimglib.com/z50II/zh-cn-prc/15-08.html) of 4176 × 2784, the center should scale to (2478, 748.5). I get (2608, 534), which matches subtracting the margins of a centered crop instead. At half resolution the normalized center is unchanged. At medium size a central box also changes dimensions, so checking only its center can miss the distinction.

My [reproducer](replay.py) calls the pinned metadata module on blank JPEGs with synthetic records. The 42 cases include a positive control where a Z5II center crop really is intended. On seven full-resolution Z50II camera JPEGs I saw the expected box counts with this revision. I have not verified that a real camera preserves precisely this AF record at medium size, and I did not run the GUI.

I also tried the pinned full-image and metadata functions on 20 public NEFs. These test aspect ratio changes, a separate question from medium JPEGs. On raw.pixls.us Z50II sample 7765 the chosen embedded image is 3712 × 3712, the AF canvas is 5568 × 3712, and the recorded box is 278 × 276. The returned box spans about 185.33 × 276 output pixels. A centered crop with unchanged pixel pitch would keep the width at 278. I lack a camera playback reference to decide which mapping is intended.

Would it make sense to prefer explicit crop metadata, or leave the mapping unconfirmed when the same size ratio could also mean full-field resizing?
