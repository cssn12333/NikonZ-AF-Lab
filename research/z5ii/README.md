# Z5II 的 11 份样片与 287 条坐标

[样本库与离线交互页](https://github.com/cssn12333/NikonZ-AF-Samples) · [坐标公式及版本](../../af-lab/docs/z5-metadata.md) · [无照片的离线格点图](../../af-lab/examples/z5/map.html)

打开样本库中的 `overlay/index.html`，选择 7740 的 M12。再到 [points.csv](points.csv) 筛选 `id = 7740`、`point = M12`。NFView 的中心比完整画布参照高 12 像素，digiKam 公式的中心在画面底部以外约 595 像素。叠加页保留画外位置，未把它移回画内。这些距离描述候选算法之间的差异，尚无独立的回放坐标真值。

|表|每行的意义|如何联查|
|---|---|---|
|[af-fields.tsv](af-fields.tsv)|ExifTool 13.68 读取一份公开样片后的 16 个选定字段，11 行。|按制表符分隔。`FileName` 的数字部分是原片编号。版本和 AFInfo2 的 `0402` 建议按文本读取。|
|[frames.csv](frames.csv)|每份样片的画幅、方向、压缩、点数、对焦记录及两个未确定语义的数值，11 行。|用 `id` 联查。`focus_distance_m` 单位为米，`lens_position` 是元数据位置码，未换算为距离。|
|[points.csv](points.csv)|每个置位对应的点名、零基格点索引、图像宽高及候选中心，287 行。|用 `id` 和 `index` 或点名联合定位。相同点名可出现在不同图像。|

`word8` 和 `word76` 取自 AFInfo2 内零基偏移 8 与 76 的两个小端无符号数。`word8_in_mask` 仅检验把前者当格点编号时该位是否置位。7742 就是反例。不得由这两列指定主焦点。

`fp_full` 与 `fp_output` 比较 Focus Points 使用完整画布与输出画布的两种尺寸假设，另有 `nfview` 和 `digikam`。`_x, _y` 和 `_vs_fp_full_px` 分别为中心坐标和相对完整画布计算值的欧氏距离，单位为输出像素。`_inside` 检查裁边前中心是否仍在画内。三套软件的最终图形界面和机内回放位置还需要实际对照。

## 复算路径

在仓库根目录进入 `af-lab`，运行 `python -B -m aflab.z5 --out ../../z5-replay`。它读取[最小字段样例](../../af-lab/examples/z5/fixtures.json)，可以在没有照片的情况下重建两张 CSV。若还要回查整份原片，将 [NikonZ-AF-Samples](https://github.com/cssn12333/NikonZ-AF-Samples) 和本仓库并排放置，准备 ExifTool 13.68，然后从 `af-lab` 运行下列命令。将最后的程序路径换为本机的 ExifTool 文件。

~~~powershell
python -B -m aflab.z5 --source-dir ../../NikonZ-AF-Samples/nef --out ../../z5-replay-full --exiftool ../../exiftool
python -B -m aflab.z5_overlay --source-dir ../../NikonZ-AF-Samples/nef --out ../../z5-overlay --exiftool ../../exiftool
~~~

[生成交互页的依赖和步骤](../../af-lab/docs/z5-overlay.md)中列出了 Pillow、NumPy 和 ExifTool 的要求。输出目录在两份仓库之外。原始照片来自 [raw.pixls.us](https://raw.pixls.us/) 的 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 样本。编号、链接、长度及 SHA-256 见[样本清单](https://github.com/cssn12333/NikonZ-AF-Samples/blob/main/manifest.csv)。不含个人实拍。
