# Z5II 原片中每隔 12 行，蓝位残差都会变小吗

**7 份 Z5II 无损 NEF 在同一组蓝色位置出现了最低的水平插值残差。** 行号从未旋转的 RAW 数组顶端 0 开始，除以 12 余 9，即 9、21、33……这一组。3 份 CC0 样本的残差相对其余五组低约 27%。再查 4 份其他来源的样本，降幅从 4.86% 到 35.70%，有一张没达到预设的 10% 门槛。

[交互看 11 份样本与四个色位](../examples/rows/explore.html)　·　[独立频谱复核](spectral.md)　·　[行坐标与公开源码](row-coordinates.md)　·　[小窗口评分](row-roi.md)　·　[给上游的英文问题草稿](../examples/rows/upstream.md)

## 这能回答视频里的哪一层问题

[视频第 3 期 00:19 起](https://www.bilibili.com/video/BV1tvC6zXETm/?t=19)引出了测距支撑范围与识别框的差异。前期[六期对照](../../af-lab/docs/landscape.md)里，能查到的周期旁证主要来自其他型号。这次在 Z5II 拍摄、保存并解码的原始数组里找到了稳定的数值特征。

**“处理过的某类行有统计差异”是可复算的观察。** 产生差异的物理像素、插值方向、读出通道及机内算法仍有多种可能。文件里没有左右子孔径原始测量，无法仅凭余数 9 推断相位像素掩模、AF 使用的行数、水平或垂直敏感性、AF 更新频率，也无法解释一张特定照片里眼睛为何发虚。物理结构定位需要另有传感器证据。本文不建议据此修改任何相机或 RAW 转换器参数。

## 先固定一组，再看其他文件

|文件|画幅 / ISO|有效图块|最低蓝位余数|残差降幅|同向图块比例|五项门槛|
|---|---|---:|---:|---:|---:|---|
|7745，选定位置|FX|2,542|9|27.03%|87.73%|通过|
|7744，复核|1:1|1,681|9|26.73%|90.30%|通过|
|7746，复核|DX|1,040|9|27.03%|90.67%|通过|
|DK-04|FX / 100|2,515|9|14.63%|66.12%|通过|
|DK-06|FX / 12,800|1,601|9|35.70%|98.50%|通过|
|PB-01|FX / 100|1,695|9|4.86%|61.71%|未过降幅|
|PB-02|FX / 360|2,360|9|13.64%|92.42%|通过|

**勘误**　表内保留原浮点计算值。[平手图块的整数复算](row-ties.md)将 DK-04 的同向比例修正为 66.08%，PB-01 为 61.30%。降幅与通过情况不变。后续引用同向比例请用修正值。

[主表](../examples/rows/primary.csv)　·　[后四张](../examples/rows/holdout.csv)　·　[原方案](../examples/rows/protocol.json)　·　[追加方案](../examples/rows/replication.json)

1. [raw.pixls.us 公开档案](https://raw.pixls.us/)的 11 份 Z5II 文件逐一对照[原片摘要](../../af-lab/examples/z5/fixtures.json)。本机 rawpy 0.28.0、LibRaw 0.22.2 对 8 份 HE / HE★ 给出 `LibRawDataError`。未把这 8 份当成阴性或坏文件，也未改用预览图。其余三份按上述顺序研究。[样本名称](../../af-lab/docs/z5-metadata.md)与 URL 中的位深描述可能误导，按完整散列与 RAW 子目录识别。三个画幅来自同一批归档，不能当三台相机。
2. 先依据 [Z6 的水平滤波研究](https://photonstophotos.net/GeneralTopics/Sensors_%26_Raw/Sensor_Analysis_Primer/Energy_Spectra_and_Filtering.htm)指定蓝位、每 12 行和水平残差。在 FX 的 6 种蓝位中挑残差最小的一种，后两张固定检验同一位置。DX 记录的顶部偏移 684 也是 12 的倍数，无法通过它判别物理传感器原点和文件原点。
3. 看到第一批结果后，另定四份不同来源的 FX 文件作为外部检查。在[已有清单](gallery.md)里选既有完整样片、同一来源最高 ISO、另一来源首张和并列最高 ISO 中编号最小者。[dkamera](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html)与 [Photography Blog](https://www.photographyblog.com/reviews/nikon_z5_ii_review)各两份，均核对[完整 SHA-256](../examples/rows/checked.csv)与原来的头部。只提供数值。四份均须通过才算完整复现，实际 **3/4，未达到**。场景、亮度和 ISO 同时变化，不能归因为单一设置。
4. 七张均记录同一镜头型号 NIKKOR Z 24–70mm f/4 S、相同机身固件字段 01.00.d1。缺少用户设备、其他版本、测试靶与独立同场对照。七份文件已包含在[三份清单的并集](cohort.md)中，不重复加拍摄次数。

## 一格数字如何得到

用 [rawpy 的 raw_image](https://letmaik.github.io/rawpy/api/rawpy.RawPy.html) 直接取未去马赛克数组。核对 RGGB、色号、边距和位深。相邻同色样本隔 2 个原始像素。用下式评价中心值相对左右邻居的偏离程度，低值表示原始数字沿行方向更接近局部直线。

~~~text
H(y,x) = |2 × I(y,x) − I(y,x−2) − I(y,x+2)|
~~~

把每个色位单独抽出，四边各略去 24 个同色位置，按完整 48 × 48 同色小块分析。每个块按原行号除以 12 的余数分为六组。三点都须高于黑电平加 32、低于白电平的 95%。每组至少保留一半位置，且六个组内中位数的中位数至少为 2。各组中位数加 0.5 取自然对数，与另外五组的平均对数作差。保留图块等权，差值均值为 d，报告 100 × (1 − exp(d))%。**此降幅不是光量损失，也不是相位像素占比。** 同向比例为对数差小于零的图块占比。

要求至少 100 个有效块、该位置是唯一最低点、降幅至少 10%、同向比例超过 60%、随机轮换尾部比例不高于 0.01。每次把同一 96 原行带内所有横向块一起轮换六组，保留带内横向关联。做 8,192 次，FX 初选时每次重选最低组，其余 Z5II 用指定组。七份文件均无更极端的随机轮换，加一修正为 1/8,193。这个检验依赖行带可轮换的假设，衡量同一画面内位置的一致性，不是跨相机的统计显著性。[行带汇总](../examples/rows/bands.csv)与[源码](../afnight/rows.py)可复算。

## 换方向、换解码器、换机型

- 7745 的蓝位左右各隔 4 个原像素时，余 9 的降幅仍有 19.30%。上下各隔 2 个原像素时为 30.41%，竖直比较本身会把特殊行带到相邻组。绿色 G1 的特征集中在余 8、10，G2 在余 9 也有较小变化。[主表全部色位](../examples/rows/phases.csv)　·　[外部四份全部色位](../examples/rows/holdout_phases.csv)
- [四个对照](../examples/rows/refs.csv)各自选最强位置。Z6、Z6II、Zf 的蓝位最低点均为余 9，降幅分别 21.09%、11.43%、20.29%。D750 为余 5，只有 0.20%，轮换比例 0.701。各机型只有一张，采集条件不同。
- [另一种独立方法](spectral.md)从行频谱选中 G1，Z6 和 Zf 通过，Z6II 和 D750 未通过。Z6II 蓝位水平插值残差和绿色谱峰的判据不同。此前[频谱手册](https://photonstophotos.net/GeneralTopics/Sensors_%26_Raw/Sensor_Analysis_Primer/Energy_Spectra_and_Repeating_Patterns.htm)也展示过 Z6 与 Z6II 谱形的差异。这些结果可以同时成立。

## 两套解码器为何不是逐点相同

用 [dnglab v0.8.0](https://github.com/dnglab/dnglab/releases/tag/v0.8.0) 原始像素输出，与 LibRaw 在完全相同坐标逐点比较。11 份文件共 247,351,424 个样本，其中 64,079,493 个相同，183,271,931 个 dnglab 小 1，没有其他差值。因此原定的逐点一致检查 **0/11 通过**。[原始对照](../examples/rows/decoders.csv)保留双方摘要。

[Fornax 已记录这种差一档的现象](https://github.com/Glatzel/fornax/blob/30d9629226c7030eeb4176515c2a817ed0e9a127/docs/reference/decoders/reference/nikon-nef.md#L192-L203)。这里增加了位置级验证。根据 [NEF 解码路径](https://github.com/dnglab/dnglab/blob/v0.8.0/rawler/src/decoders/nef.rs#L627-L690)及[抖动计算](https://github.com/dnglab/dnglab/blob/v0.8.0/rawler/src/bits.rs#L215-L254)，对 14 位、线性表为恒等映射的 `0x4630` 路径，用数据段前 24 位产生确定序列，预测哪些位置会少 1。**全部样本预测吻合。** 将起始值最低位翻转作为负对照，留下 91,604,727 处不匹配。[预测表](../examples/rows/prediction.csv)　·　[独立英文复现说明](../examples/rows/dither.md)

[重做蓝位检验](../examples/rows/decoder_change.csv)，7 张 Z5II 的降幅最大只变动 0.222 个百分点，最低位置和通过状态都没变。因此不能把行周期归咎于这里识别出的解码差异。两套软件共有的处理以及写入文件之前的处理仍未排除。

## 从本地文件复算

在 `night-lab` 运行。按样本表命名，可将七张 CC0 的 NEF 放在一个文件夹中。这三条命令只读取指定文件，不下载输入。可选的第二、三条需要本机已取得对应版本的 dnglab 可执行文件。要补四张评测图，在 `--inputs` 后追加本地目录，并给第二、三条加 `--include-reviews`。

~~~powershell
python -B -m afnight.rows --inputs ../private/cc0 --out ../private/rows-new
python -B -m afnight.row_replica --inputs ../private/cc0 --dnglab ../private/tools/dnglab.exe --out ../private/equality-new
python -B -m afnight.row_sensitivity --inputs ../private/cc0 --dnglab ../private/tools/dnglab.exe --out ../private/compare-new
~~~

所有命令核对输入散列。若仅复核一个案例，按[英文小实验](../examples/rows/dither.md)把所链接的 Python 文件和本地样本放在同一目录即可。
