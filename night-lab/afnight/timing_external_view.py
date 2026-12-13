"""An illustration selected after scoring, followed by the protocol's primary table."""


def draw(rows, summary):
    from . import timing_external as te

    raw = te.group_curves(rows)[70, 190, 0]
    hits = te.track(raw, 10, "center")
    final = te.suffix(hits)
    focus = sorted((r for r in summary if int(r["band_pct"]) == 10 and int(r["shift_px"]) == 0
                    and r["ink"] == "center" and r["sign"] == "both"), key=lambda r: int(r["step_ms"]))
    ink, teal, rust, muted, light = "#102d32", "#087165", "#a34826", "#486263", "#d2ded4"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1140" height="806" viewBox="0 0 1140 806">',
           '<title>同一条调焦曲线，两种稀疏采样结果</title>',
           '<desc>电流从 70 变为 190 mA。第一组五次均达标，但中间仍越界。'
           '第二组直到第三次才见达标，漏看早先的短暂达标。表格列出六条轨迹各相位的重采样结果。</desc>',
           '<metadata>Adapted from Daisuke Iwai, Hidetoshi Izawa, Kenji Kashima, Tatsuyuki Ueda '
           'and Kosuke Sato, © The Author(s) 2019, https://doi.org/10.1038/s41598-019-48900-z '
           'Fig. 1(b), https://creativecommons.org/licenses/by/4.0/ . Digitized and reanalysed.</metadata>',
           '<rect width="1140" height="806" fill="#f4f4ef"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def label(x, y, s, size=17, color=ink, anchor="start", weight=400):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
                   f'font-weight="{weight}">{s}</text>')

    def line(x, y, xx, yy, color=light, width=1):
        svg.append(f'<path d="M{x} {y}L{xx} {yy}" stroke="{color}" stroke-width="{width}"/>')

    label(46, 54, "同一条调焦曲线，晚一点采样会看到什么？", 30, weight=700)
    label(1092, 51, "电调透镜实测图  /  不代表相机 AF", 17, teal, "end", 600)
    label(46, 93, "事后选例  ·  70 → 190 mA  ·  两组都每 4 ms 采一次，相差 1.25 ms。容差为光焦度阶跃幅度的 ±10%。", 18, muted)

    def x(i):
        return 212 + i * 10.8

    label(46, 152, "每 0.25 ms 读图", 17)
    label(46, 209, "从 2.25 ms 开始", 17)
    label(46, 259, "从 3.50 ms 开始", 17)
    for i in range(0, 81, 8):
        line(x(i), 121, x(i), 273)
        label(x(i), 297, str(i // 4), 16, muted, "middle")
    label(46, 297, "图示时间 / ms", 16, muted)
    for i, (r, hit) in enumerate(zip(raw, hits)):
        color = teal if hit else rust
        svg.append(f'<rect width="9" height="24" x="{x(i)-4.5}" y="134" fill="{color}"/>')
        if int(r["clipped"]):
            line(x(i)-3, 151, x(i)+3, 141, "#f4f4ef", 1.5)
    for phase, y in ((9, 203), (14, 253)):
        for i in range(phase, 80, 16):
            if hits[i]:
                svg.append(f'<circle cx="{x(i)}" cy="{y}" r="7" fill="{teal}"/>')
            else:
                svg.append(f'<rect x="{x(i)-7}" y="{y-7}" width="14" height="14" fill="{rust}"/>')
    line(x(final), 125, x(final), 167, ink, 2)
    label(x(final)+8, 182, f"{final/4:.2f} ms 起图中持续达标", 16, ink, "start", 600)
    label(46, 337, "绿色达标", 16, teal, weight=600)
    label(153, 337, "赭色越界", 16, rust, weight=600)
    label(260, 337, "斜线表示曲线超出图框。第一组五点全达标，却漏掉了 7.50 ms 的越界。", 16, muted)
    label(260, 363, "第二组直到 11.50 ms 才见达标，漏掉了 2.25 ms 的短暂达标。", 16, muted)
    line(46, 388, 1092, 388)
    label(46, 431, "六条曲线的全部采样相位", 24, weight=700)
    label(46, 466, "下表统计曲线与相位的组合数。同一条曲线的不同相位互相关联。", 17, muted)
    headers = [(107, "间隔 / ms"), (245, "组合数"), (397, "首次偏早"), (567, "连续两次偏早"),
               (754, "未见连续两次"), (967, "漏看后续越界")]
    for xx, name in headers:
        label(xx, 515, name, 17, muted, "middle")
    line(46, 530, 1092, 530)
    for k, r in enumerate(focus):
        values = (r["step_ms"], r["n"], r["first_early"], r["pair_early"],
                  int(r["valid_suffix"])-int(r["observed_pair"]), r["missed_relapse"])
        for (xx, _), v in zip(headers, values):
            highlight = int(r["step_ms"]) == 4
            label(xx, 563+36*k, str(v), 20, teal if highlight else ink, "middle", 700 if highlight else 400)
    line(46, 690, 1092, 690)
    label(46, 727, "偏早指早于图中最后一段连续达标的起点。连续达标以第二次为准。漏看后续越界计入首次偏早。", 16, muted)
    label(46, 770, "图源  Iwai 等，Scientific Reports 9, 12365 (2019) 图 1b   ·   CC BY 4.0   ·   重新读图与统计   ·   观察截至 19.75 ms", 15, muted)
    return "\n".join(svg+["</g></svg>"])+"\n"
