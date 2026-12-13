"""Factorial stress check for the blind-review gradient diagnostic, using synthetic pixels only."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .burst import demo_files, roi_box, tenengrad


# Geometry and Gaussian radii correspond to burst.demo_files, with the right
# and bottom endpoints excluded. Radius labels refer to Pillow, not optics.
TARGET = np.s_[107:470, 251:614]
OFFSETS = (0, 20, 40, 80, 160, 240)


def check():
    """Return four crossed target/background cases plus three noise controls."""
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        demo_files(folder)
        with Image.open(folder / "MF/demo_001.png") as mf, \
             Image.open(folder / "A01/demo_003.png") as a3:
            ref, blurred = np.array(mf), np.array(a3)
    if ref.shape != (576, 864) or blurred.shape != ref.shape:
        raise ValueError("演示图尺寸变化，请重新核实目标边界与模糊半径。")
    noise = np.random.default_rng(812).standard_normal(ref.shape)
    size = ref.shape[::-1]
    x, y, right, bottom = roi_box(size)
    boxes = {dx: roi_box(size, (x+dx, y, right-x, bottom-y)) for dx in OFFSETS}
    rows = []
    for radius, target in ((0.25, ref), (2.6, blurred)):
        for bg_radius, background in ((2.4, ref), (0.1, blurred)):
            frame = background.copy()
            frame[TARGET] = target[TARGET]
            levels = (0, 8, 16, 32) if target is blurred and background is ref else (0,)
            for sigma in levels:
                pixels = np.clip(np.rint(frame + sigma * noise), 0, 255).astype(np.uint8)
                row = dict(synthetic=1, target_radius=radius, background_radius=bg_radius,
                           noise_sigma=sigma, full=round(tenengrad(pixels), 5))
                for dx, (left, top, r, b) in boxes.items():
                    row[f"roi_dx{dx}"] = round(tenengrad(pixels[top:b, left:r]), 5)
                rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="用合成图复核整图与固定裁片的梯度失真情形。")
    parser.add_argument("--out", type=Path, required=True, help="写入 check.csv 的目录")
    args = parser.parse_args(argv)
    rows = check()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "check.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{path}  共 {len(rows)} 组合成条件，无真机数据。")


if __name__ == "__main__":
    main()
