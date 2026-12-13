"""Small standalone dot plot for the two largest distance codes at 120 mm."""
from html import escape


def far_plot(rows):
    at_120 = [r for r in rows if r["exif_mm"] == "120" and r["nikon_mm"] == 120]
    codes = sorted({r["distance_code"] for r in at_120}, reverse=True)[:2]
    visible = sorted((r for r in at_120 if r["distance_code"] in codes),
                     key=lambda r: (-r["distance_code"], r["position"]))
    if len(visible) != 10 or any(not 0 <= r["position"] <= 1800 for r in visible):
        raise ValueError("This chart is laid out for the fixed sample only")
    ink, dim, teal, rust, grid = "#102d32", "#486363", "#096e65", "#a5401c", "#d4dcd7"
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1140" height="705" viewBox="0 0 1140 705"'
           ' role="img" aria-labelledby="title description">',
           '<title id="title">120 mm 同一距离码下的不同镜位</title>',
           '<desc id="description">距离码 33143 同时出现无穷远和 17.4 米的显示。'
           '距离码 30073 同时出现位置 1432、1485 和 1676。</desc>',
           '<rect width="1140" height="705" fill="#f6f6f1"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def label(x, y, text, size=16, color=ink, weight=400, anchor="start"):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(text))}</text>')

    label(40, 51, "同一距离码，镜位仍然不同", 30, weight=700)
    label(1100, 49, "NIKKOR Z 24–120mm f/4 S    /    120 mm", 18, teal, 600, "end")
    label(40, 89, "从 12 份长焦端文件头中取距离码最大的两组。每行一份，按组内位置码排序。", 17, dim)
    label(40, 132, "距离码", color=dim)
    label(148, 132, "机身", color=dim)
    label(229, 132, "样本", color=dim)
    label(347, 132, "模式", color=dim)
    label(430, 132, "步数码", color=dim)
    label(521, 132, "加 -u 显示", color=dim)
    label(654, 132, "镜位码", color=dim)
    for i in range(5):
        x = 654 + 108 * i
        label(x, 163, i * 500, 14, dim, anchor="middle")
        out.append(f'<path d="M{x} 175V608" stroke="{grid}"/>')
    group = None
    for j, r in enumerate(visible):
        y = 202 + j * 42 + (21 if r["distance_code"] == codes[1] else 0)
        if group != r["distance_code"]:
            group = r["distance_code"]
            label(40, y, group, 18, ink, 700)
            out.append(f'<path d="M40 {y-27}H1100" stroke="{grid}"/>')
        color = rust if r["steps"] == 0 else teal
        body = r["model"].replace("NIKON ", "").replace(" ", "").replace("_2", "II")
        label(148, y, body, 17, ink, 600)
        label(229, y, r["file"].split(".")[0], 17)
        label(347, y, r["mode"], 17)
        label(454, y, r["steps"], 17, color, 600, "middle")
        label(521, y, r["distance_display"], 17, color, 600)
        x = 654 + 108 * r["position"] / 500
        out.append(f'<circle cx="{x:.2f}" cy="{y-6}" r="6" fill="{color}"/>')
        label(round(x, 2) + 13, y, r["position"], 17, color, 600)
    out.append(f'<path d="M40 624H1100" stroke="{grid}"/>')
    label(40, 655, "距离码为 33143 的 7 份记录，默认都显示 17.4 m。ExifTool 13.68 加 -u 后，其中步数码为 0 的 5 份改为 Inf。", 16, ink)
    label(40, 683, "这些样张没有独立测量的目标距离。位置码之差不能直接换算成失焦量。", 16, dim)
    return "\n".join([*out, "</g>", "</svg>", ""])

