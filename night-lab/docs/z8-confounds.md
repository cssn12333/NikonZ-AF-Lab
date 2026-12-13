# Z8 的 FocusResult 能单独说明曝光时清晰吗？

**这批表无法把末次对焦结果、拍摄先后和镜位变化分开。** 34 趟连拍只有 4 趟同时出现 `FocusResult=0` 和 `1`。同一趟里取一张 0、一张 1，要求同框、同曝光、同距离码，分数更高的一张有 **384/389** 次是 1（98.7%）。把分数遮住，直接挑拍得更晚的一张，有 **385/389** 次是 1。再要求镜位码也完全相同，**没有一对**。

在这批记录中，单靠帧序就能得到近似的对应比例。不能把上面的 98.7% 当成机身判焦准确率。原表没有独立的清晰度盲评，也没有与每次曝光配对的取景器颜色记录。

![四次同框变化附近的分数、末次结果、保持位及镜位码](../examples/z8-confounds/changes.svg)

## 先把几个容易混淆的标志拆开

本次只读 Tony-Liu217 公开的 Z8 实验观测版本 04.24 的[逐帧表][frames]、[逐趟表][bursts]和[清洗清单][manifest]。固定提交为 `3e77842768520eded453d0a0907fa7e2c874fd68`。以下都是查看已有资料后的探索性复算。

- [上游读取的 focus_result][result]来自 AFInfo2 的 0x4A 字节。[ExifTool 的说明][exif]将 AF-S 和 AF-C 下的这个值解释为末次 AF 操作的结果。表中共有 1,611 个 1 和 40 个 0。本文用数值称呼它，不对原片作清晰或失焦判定。
- [实验遥测的译码][decode]另有 `af_focus_status` 及 `lock_hold_bit`。前者取一个状态字节的低四位，后者取同一字节的第 4 位，最低位从 0 算起。这个版本的 [lock_flag][alias] 由 `af_focus_status==2` 直接算出，把两列都当成支持证据会重复计数。
- [框内分数 box_tenengrad][score]取自图像梯度，NEF 使用内嵌 JPEG。测量区域由机身框决定。纹理、抖动、降噪和锐化都可能改变分数。镜位码是实验遥测的 `hw_lens_enc_clean`，与原厂镜头位置字段或曝光时真实焦平面的对应未经标定。

[标志交叉表](../examples/z8-confounds/flags.csv)揭示了另一层混杂。在 1,645 帧有实验状态的记录中，**AF-S 的 172 帧全部标为 1（DRIVING），AF-C 的 1,473 帧全部标为 2（IN_FOCUS_LOCKED）**。所有 40 个 FocusResult 为 0 的记录也标为 IN_FOCUS_LOCKED。每趟内部该状态都不变，无法估计它在同一种模式里与清晰度的关系。英文名称是上游译码标签，这种一一对应仅限本样本。

|有实验状态的 AF-C 记录|保持位为 0|保持位为 1|
|---|---:|---:|
|FocusResult 为 0|34|6|
|FocusResult 为 1|4|1,429|

左下角 4 帧全是各趟留下的最后一帧，分属 B04、B18、B28、B34。只有 B04 与前一张同框，分数比为 0.977，镜位码未动。另三趟最后一张都换框，且没有下一帧可核对。不能由此推断保持位下降必然表示失焦或松开快门。

## 真正换过标志的四趟

先取原编号相邻的照片，逐趟检查所有跳变。表中 t 为 FocusResult 取新值时的趟内帧号，从 0 开始。前后比用后一张分数除以前一张，码差也按后减前。四行在 t−2 至 t+1 均同框、同曝光、同距离码。上图将各趟 t 的分数定为 100%，不能用图中高度比较不同靶标的绝对清晰度。

|趟与原记录|结果变化|t|t−2 → t−1 分数比|t−1 → t 分数比|这两步的镜位码差|
|---|---|---:|---:|---:|---:|
|[B03][b03]，固定靶|0 → 1|11|3.390|1.119|−87、−13|
|[B04][b04]，固定靶|0 → 1|9|1.431|1.013|−21、−6|
|[B05][b05]，固定靶|0 → 1|17|4.101|0.979|−158、−3|
|[B14][b14]，带前景鸟靶|1 → 0|32|1.319|1.373|+101、−10|

前三趟的保持位都在 t−1 从 0 变 1。分数较大幅度的上升也在前一步，B05 到 t 还略降。但三次都来自固定靶开始追焦，且前一步镜位码变化更大。时间顺序、镜位和保持位一起变化，无法断言标志有固定的一帧延迟。

B14 提供了相反方向的例子。第 31 到 32 帧，结果从 1 变 0，分数反而提高了约 37%。第 32–34 帧结果连续为 0，保持位始终为 1。第 35 帧恢复为 1 时框已经变化。全部 5 次结果跳变和 7 次保持位跳变均保留在[变化表](../examples/z8-confounds/changes.csv)，其中 raw_line 按原 CSV 表头为第 1 行计数。

## 389 对是怎样产生的？

在同一趟内把两种结果的可用照片两两组合。曝光要求 ISO、快门和光圈相同。框要求参考画幅宽高、中心和框宽高六个数都相同。距离码取非空且一致的 `lens_dist_code`。它和实验镜位码是两个变量。

|趟|参与的 0 / 1 照片数|配对数|分数较高的是 1|拍得较晚的是 1|最小镜位码绝对差|
|---|---:|---:|---:|---:|---:|
|B03|4 / 28|112|112|112|13|
|B04|9 / 14|126|126|126|1|
|B05|7 / 21|147|146|147|3|
|B14|2 / 2|4|0|0|4|

**389 对只来自 87 张照片。** 固定靶三趟的 0 全在开头，贡献 385 对。B14 恰好相反，符合限制的两张 1 都在两张 0 前面，分数也都较低。把每趟的比例等权平均，分数排序为 74.83%，记录顺序为 75%。时间对照完全不用图像或镜位。这只是给定一对不同标志后的事后比较，无法事先预测哪张可用。

[逐趟配对表](../examples/z8-confounds/pairs.csv)还列出四个收紧或放宽的对照。下列各行沿用同曝光、同距离码，每种条件单独比较。

|条件|剩余配对|分数较高的是 1|拍得较晚的是 1|
|---|---:|---:|---:|
|同框，限原编号相邻|4|2|3|
|同框，镜位码差至多 9|36|34|35|
|同框，镜位码相同|0|无可比数据|无可比数据|
|允许换框，镜位码相同|2|2|2|

至多 9 码沿用[相邻帧研究](z8-direction.md)的小步边界。36 对只用了 3 张结果为 0 的照片，仍有大量重复。放宽框限制后仅有的两对均在 B14，分别为[第 32、33 帧][b14]与[第 63、62 帧][b14tail]。这两对都换了评分框，拍摄间隔也分别拉长到 31 和 29 个帧号。

## 标志与镜位码全相同，分数还能变吗？

再看 500 PF、AF-C、鸟类识别的 25 趟。只取结果、保持位、锁定标志都为 1 的可用记录，按趟、曝光、框、距离码和镜位码全部相同分组。允许不相邻，按时间取每个重复组最先出现的两张，每张照片最多用一次。

- 1,286 张符合条件。其中 506 张构成 181 个重复组，剩下 780 张没有组内对照。最先两张的高低分数比中位数为 1.049，2/181 组至少相差两倍，分别是 [B17 第 26、27 帧][b17]和 [B28 第 41、45 帧][b28]。
- 若每组改取最高与最低分，4/181 组达到两倍，涉及 3 趟。最大为 [B28 同一镜位码出现 8 次的组][b28long]，高低比 2.491。组越大越有机会取到极值，这个数不能当作一对随机照片的期望差异。

见[重复组表](../examples/z8-confounds/repeat.csv)。这些反例只说明此处记录的字段不能唯一决定框内梯度。相同坐标不保证纹理相同，相同镜位码也不保证曝光时镜片位置相同。没有据此判废任何照片。

## 分母与复算

[逐趟核对](../examples/z8-confounds/support.csv)覆盖 34 趟、1,651 帧。各趟内部的 ISO、快门和光圈都不变，无法单独评估它们在趟内的效果。各趟编号和快门序号连续。B18 开头 6 帧无实验状态、有效框和分数，虽都记录结果 1，仍排除在分数比较之外。另排除[上游标记回退][clean]的 28 帧，其中 24 帧曾补入替代码，4 帧镜位留空。余 1,617 帧满足框有效、正分数、曝光齐全且有未回退镜位的条件。另有 199 帧距离码空白，均在 B31–B34，未将空白配成同码。

[清洗过程][clean]本身就用到 FocusResult 来标记开头追焦。因此没有先按稳态筛选，更没有拿清洗标签当作独立真值。若先限稳态，会丢掉 40 张结果为 0 中的 37 张。相邻比较不跨缺值。上述四趟由观察结果后选择，无独立留出，不做总体概率推断。

[复算程序](../afnight/z8_confounds.py)只用 Python 标准库，从固定版本的三份本地数据核验完整 SHA-256。把上面三个来源链接的原始文件按原名放在同一目录，在 night-lab 运行。第一条核对附表与图，加 `--out ../private/night/z8-confounds/replay` 可另存到新目录。[测试](../tests/test_z8_confounds.py)还用内存 SQL 独立连接逐帧表核对分母。若没有本地原表，跳过两项依赖它的测试。

~~~powershell
python -B -m afnight.z8_confounds --data ../private/data/z8
python -B -m unittest discover -s tests -p test_z8_confounds.py -v
~~~

[frames]: https://raw.githubusercontent.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv
[bursts]: https://raw.githubusercontent.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/bursts_cleaned.csv
[manifest]: https://raw.githubusercontent.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/cleaning_manifest.json
[exif]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4990-L4996
[result]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/firmware_telemetry/af_telemetry_decode.py#L471-L486
[decode]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/firmware_telemetry/af_telemetry_decode.py#L573-L590
[alias]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/firmware_telemetry/af_telemetry_decode.py#L620-L631
[score]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/firmware_telemetry/af_telemetry_decode.py#L242-L285
[clean]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/firmware_telemetry/clean_official_dataset.py#L129-L173
[b03]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L66-L69
[b04]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L103-L106
[b05]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L134-L137
[b14]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L539-L544
[b14tail]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L571-L572
[b17]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L721-L722
[b28]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L1299-L1304
[b28long]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv#L1323-L1352
