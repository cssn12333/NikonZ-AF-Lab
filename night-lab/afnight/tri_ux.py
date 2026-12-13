"""把含尺寸提示的摆位计算器附到 tri_target 生成的打印页和距离表旁。"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
import re

TEMPLATE = Path(__file__).resolve().parents[1] / "examples/tri-target/index.html"
FIELDS = ("f_mm", "aperture", "distance_m", "diameter_px")


def add_planner(folder: Path) -> Path:
    """保留原始距离表和打印页。单组参数用于设置网页的初始值。"""
    if not (folder / "print.html").is_file():
        raise ValueError("请选择 tri_target 生成的目录，缺少 print.html。")
    with (folder / "distances.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or len(rows) % 3:
        raise ValueError("距离表应每组三行。")
    page = TEMPLATE.read_text(encoding="utf-8")
    # 独立生成的目录没有研究首页等上级文件。
    page = re.sub(r'<nav>(.*?)<a .*?</nav>', r'<nav>\1</nav>', page, count=1)
    page = re.sub(r'<div class="footer">.*?</div>',
                  '<div class="footer"><a href="distances.csv">本次生成的距离表</a></div>',
                  page, count=1)
    if len(rows) == 3:
        for key, field in zip("fndb", FIELDS):
            value = float(rows[0][field])
            if not math.isfinite(value) or value <= 0:
                raise ValueError("距离表中的参数无效。")
            pattern = rf'(<input [^>]*id="{key}"[^>]*value=")[^"]*"'
            page, n = re.subn(pattern, rf'\g<1>{value}"', page)
            if n != 1:
                raise ValueError("未找到唯一的摆位参数框。")
    target = folder / "index.html"
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=Path, required=True, help="tri_target 的输出目录")
    args = parser.parse_args()
    print(add_planner(args.targets))


if __name__ == "__main__":
    main()
