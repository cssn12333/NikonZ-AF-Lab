# Z5II 照片的两个 FNumber 能告诉我们对焦光圈吗？

**同一张照片可以有两个不同的 FNumber。** 一个在标准 EXIF 里，记录拍摄 f 值。另一个在尼康的镜头数据里，读得出数值，却不知道它对应哪个时刻。仅凭第二个值，无法判断相机在某次 AF 测量时把光圈开到了多大。

对 24–120mm f/4 S，现有 Z5II 清单正好暴露了一个缺口。8 张中 7 张拍在 f/4，1 张拍在 f/5。**没有一张拍在 f/8，也没有一张收光圈拍的 AF-C。** 想查收光圈会不会影响合焦，可以按[固定焦位和重新对焦的 8 张对照](aperture.md)另拍。

[逐次记录](../examples/aperture-data/records.csv) · [原始码分布](../examples/aperture-data/codes.csv) · [按条件计数](../examples/aperture-data/groups.csv) · [Z5II 逐组明细](../examples/aperture-data/settings.csv) · [摘要与散列](../examples/aperture-data/summary.json) · [复核程序](../afnight/aperture_data.py)

## 三张照片，连镜位码都相同

[归档清单](../examples/shift/catalog.csv)中的这三份 NEF 都记录了 Z5II、机身固件字段 `01.00.d1`、NIKKOR Z 24–70mm f/4 S、镜头固件字段 `1.0.1`、24 mm、AF-A、1/400 秒、ISO 100 和拍摄光圈 f/7.1。它们的最大光圈码都是 1152，对应 f/4。再核对[镜位相关字段][position]，距离码同为 30685，步数码为 1，绝对镜位码为 16。

| 归档 ID | 裁切与 NEF 压缩记录 | LensData 偏移 0x38 的整数 | 换算 f 值 |
|---|---|---:|---:|
| 7736 | 16∶9，高效率 | 1248 | 4.757 |
| 7738 | FX 未裁切，高效率 | 1488 | 7.336 |
| 7745 | FX 未裁切，无损 | 1296 | 5.187 |

首两张相差 240 码，按这个字段的刻度相当于 1.25 挡。后两张连裁切方式也相同，差了 192 码，正好 1 挡。**即使知道上段所有字段，也无法唯一推出 0x38。** 这些差值没有测量叶片的动作。裁切、压缩组合确有变化，目标、照明以及按钮时序未受控制。不能把差异归因于压缩或 AF-A，也不能把相同的镜位码当作镜组物理位置相同的证明。

这三张是看到差异后特意找的例子。把该组 11 张全列出来，仍然只有一种拍摄光圈 f/7.1，0x38 却有六种取值。1248 出现 2 次，1264、1280、1296 各 1 次，1472 有 4 次，1488 有 2 次。这里能直接读全部 11 份头部，无需解码像素，也就不受[行残差实验](rows.md)只用其中 3 份无损原片的限制。

## 哪个字段叫什么

这里按原版 ExifTool 13.68 区分字段。`0x38` 从**解密后的 LensData 块开头**按字节从零数。它不能直接用作文件偏移。Z5II 样本的版本字串是 `0802`。在 [Nikon.pm 的分派条件][route]中，`0800`、`0801`、`0802` 共用名为 `LensData0800` 的表，块的前四字节保留，后续数据解密，表内按小端读取。

| 位置 | ExifTool 名称 | 在本次核对中的用法 |
|---|---|---|
| [ExifIFD 0x829d][shot] | FNumber | 无符号有理数，本文称拍摄 f 值。没有独立测量实际开口 |
| [LensData 0x36][new] | MaxAperture | 无符号 16 位数 `q36`，作最大光圈的记录值 |
| [LensData 0x38][new] | FNumber | 无符号 16 位数 `q38`，与上行同换算公式，源码没有给出采样时刻 |
| [LensData 0x05][old] | AFAperture | 有单独的旧数据条件。这批 231 个头部的偏移 4 至 19 都为零，未触发这个字段 |

0x36 和 0x38 由[新数据条件][gate]控制。[Exiv2 0.28.7 的表][exiv]同样把十进制 56 命名为 FNumber，采用[同一公式][exivformula]，表上明确写了参考 ExifTool。这两个实现不能当作两份独立的尼康定义。未找到把 0x38 绑定到对焦、待机、预览或曝光瞬间的厂商说明。两次出现 FNumber 也不表示相机做了两次独立的光圈测量。

- 从整数 `q` 换算出 `N = 2^(q/384 − 1)`。1344 对应 5.656854，ExifTool 对此字段保留一位小数时显示 5.7。照片的标准 EXIF 可同时写着 5.6。比较两栏显示文字容易夸大这种小差别。
- 反过来，令 `x = 384 × (1 + log₂(拍摄 f 值))`。保留小数，不先取整。f 值乘 √2 时增加 192 码。下面把 `|q38 − x| ≤ 16` 算作数值接近，约为 1/12 挡，另试 32 码即 1/6 挡。这个界限用于看结果对取整有多敏感，没有给器材制定精度标准。

## 138 次 Z5II 拍摄中，哪些规则会失败

[三清单合并](cohort.md)的 231 个文件头里有 35 对同拍 JPEG 和 NEF。合并后 196 次拍摄，主组只取 Z5II 的 138 次，机身固件字段均为 `01.00.d1`。以下是既有样本的探索性比较，事先已见到[两份清单外的样片](aperture.md)。比较计数前确定了主组、16 和 32 码界限，以及 1344 和 1412 两个候选上限。后续再查相同镜位的反例。重复场景、同一来源集中拍摄都可能影响次数。

| Z5II 拍摄 f 值 | 次数 | 0x38 与拍摄值接近，16 码内 | 32 码内 | 恰为 1344 | 恰等于 0x36 |
|---|---:|---:|---:|---:|---:|
| ≤ 5.6 | 96 | 96 | 96 | 61 | 32 |
| > 5.6 | 42 | 5 | 7 | 30 | 0 |
| 共计 | 138 | 101 | 103 | 91 | 32 |

**能否把 0x38 当成拍摄光圈？** f 值不超过 5.6 的 96 次都差不到 6 码。其余 42 次中，35 次低于拍摄值超过 16 码，2 次高于拍摄值超过 16 码。后两次都是 f/7.1 对 1488，超出约 18.12 码，放宽到 32 码就归入接近。仅 1344 这一个码，已经对应了 f/5.6、6.3、7.1、8、10、11、16 七种拍摄值。

**能否把 0x38 当成最大光圈？** 138 次均用标称最大光圈恒定的镜头，`q36` 与标称值换算码都相差不超过 16。只有拍摄 f 值也落在最大光圈附近的 32 次读到 `q38 = q36`，其余 106 次均为 `q38 > q36`。六次 AF-C 全都属于前 32 次，缺少收光圈后的 AF-C 对照。

这里还有一处容易混淆的缺项。231 个 ExifIFD 均未读到 [ApertureValue 或 MaxApertureValue][apex]，无法用它们独立核实。标称范围取自 [ExifIFD LensInfo][spec]，已和 [Nikon Lens][lens] 的四个有理数逐一核对。二者在所有文件中都相同。其他机身中有可变最大光圈变焦镜头，两个端点的标称值不能直接给出中间焦段的最大光圈。

**能否假定 0x38 到 1344 就停止增加？** 数值上试算 `max(q36, min(x, 上限))`。以 1344 为上限时，有 126/138 次在 16 码以内，但其中 96 次的拍摄 f 值本来就不超过 5.6。真正能拉开差异的 42 次中只有 30 次符合。将上限换成 1412 则有 0/42 次符合。把容差放宽至 32 码，这两项仍为 30 和 0。两个简单规则都有反例，不能由频数高推断固件强制采用某个光圈。

### 大于 f/5.6 的 42 次，能分清对焦模式的影响吗？

| 对焦模式 | 镜头型号 | ExposureProgram | 次数 | 0x38 为 1344 | 其余读数 |
|---|---|---:|---:|---:|---|
| AF-S | 24–70mm f/4 S | 3 | 18 | 18 | 无 |
| AF-A | 24–70mm f/4 S | 0 | 11 | 0 | 开头所列六种 |
| 手动对焦 | 50mm f/1.8 S | 1 | 13 | 12 | OP-65 在 f/14 读到 1840，约 13.849 |
| AF-C | 无 | — | 0 | — | 无从比较 |

[ExposureProgram][program] 的 3 表示光圈优先，1 表示手动曝光，0 表示未定义。另一个字段 [ExposureMode][em] 在这组 AF-A 照片里为 0，表示自动曝光。不能由此再指定一种具体的自动程序。手动对焦也有 1344，单靠这个码认不出 AF 是否启动。

在这 42 次中，对焦模式与曝光程序一一对应。DKP-05 和开头的三张一样是 24–70mm f/4 S、镜头固件字段 1.0.1、24 mm、f/7.1，但 DKP-05 是 AF-S 和光圈优先，0x38 为 1344。对焦模式、曝光程序和素材来源一起变了。

再把主组按机型与固件、镜头名与 ID 及固件、LensData 版本、焦距、对焦模式、两项曝光模式和拍摄 f 值分组。138 次得到 49 组，18 组有重复拍摄。只有开头那一组出现多个 0x38 码。拍摄 f 值大于 5.6 的部分，逐组数有 14/16 组全部是 1344，逐次数为 30/42。去掉对焦模式再分，全部 48 组中只有一组含两种对焦模式，即 LF2-01、02 的 AF-S 与 LF2-04 的 AF-C。三张都是 24–120mm f/4 S、120 mm、f/4，两个码都为 1152。**现有数据分不开收光圈时对焦模式的影响。**

## 单看 24–120mm f/4 S

[原镜头清单](lens.md)中 32 次的镜头固件字段均为 1.0.0，`q36` 均为 1152。Z5II 的 7 次 f/4 都读到 1152，另一次 LF2-36 在 82 mm、AF-S、f/5 读到 1280，约 5.040。其余 24 次来自 Z5、Z7、Z9，只有 7 次拍摄 f 值大于 5.6。其中 6 次为 1344，Z5 的 LPB-06 在 24 mm、f/22 读到 1356，约 5.781。无法据此把其他机型的规则套到 Z5II。

[另查的 Fotopolis 两张照片](aperture.md)均为 Z5II、同款镜头、24 mm、AF-S。DSC_0282 在 f/5.6 读到 1344，DSC_0271 在 f/8 读到 1412，约 6.396，超过 1344 达 68 码。后一张直接提醒我们，原清单中 Z5II 的 18 次 AF-S 在拍摄 f 值大于 5.6 时都读到 1344，不能把这个现象外推到同一机型的其他拍摄。**两张均未加入这里的 196 次，原清单中没有 1412。** 也不能据这两张断定测距用了 f/6.4。主组没有美科 35mm f/1.8 或唯卓仕 85mm f/1.8 的样片。

## 如何复核

在 `night-lab` 下用 Python 3.10 及以上标准库即可复算公开表。第一条命令核对清单身份、脱敏记录散列、差值和各表计数，不读取照片。分组表的 `zoom` 专指 24–120mm f/4 S，`gt56` 表示拍摄 f 值大于 5.6。各组有重叠，不要跨组相加。

~~~powershell
python -B -m afnight.aperture_data
python -B -m unittest discover -s tests -p test_aperture_data.py -v
~~~

只想查一个文件时，可使用[归档 7745][cc] 的完整原片，SHA-256 为 `387d613e1f81e43a704bc349d7c64ef297880a8f306b001baf8be39856c532de`。用原版 ExifTool 13.68 实测下列读法，路径按实际位置替换。

~~~powershell
perl ./Image-ExifTool-13.68/exiftool -config '' -a -G1 -H -s -n -FNumber -MaxAperture -AFAperture -LensDataVersion ./7745.NEF
~~~

[选项][cli] `-a` 允许重名标签，`-G1 -H` 显示组和十六进制编号，`-n` 关闭打印转换。这里会同时看到 `ExifIFD 0x829d = 7.1`、`Nikon 0x0038 = 5.18735821860404`、`Nikon 0x0036 = 4`、版本 `0802`。`-n` 显示的是公式换算值，直接读取整数用 [Perl API 的 Raw][api]。本处两个光圈码没有额外的 RawConv，不能把这个读法直接套到[距离码](lens.md)。

如果持有有权使用的三份清单文件或足长前缀，按[合并说明](cohort.md)用清单代号命名。需要 Perl、JSON::PP 和原版 ExifTool 13.68。输出目录须未存在。

~~~powershell
python -B -m afnight.aperture_data --gallery-dir ./inputs/gallery --shift-dir ./inputs/shift --lens-dir ./inputs/lens --exiftool ./Image-ExifTool-13.68/exiftool --out ./aperture-replay
~~~

1. 对照[图库](../examples/gallery/headers.csv)、[归档](../examples/shift/catalog.csv)、[镜头](../examples/lens/headers.csv)逐项核验前缀长度和散列，重建[配对表](../examples/cohort/exposures.csv)。普通读取和开启未知字段读取都保留重名标签、关闭合成标签，按组名和编号筛选。两次的 0x36 与 0x38 的整数、换算值和打印结果逐份一致。沿用[原镜头脚本](../afnight/lens_extract.py)的警告白名单，允许 NEF 前缀出现 SubIFD 或 GPS 目录警告，也允许 OrientationOffset、AutoCaptureOffset 数据过短的轻微警告。没有验证每个文件其余部分是否完整。
2. 第三遍在 ExifTool [解密后、按表解释前][boundary]只读检查 LensData，直接解出小端整数，和 API 的 Raw 对照。再用 Python 的 `exp((q − 384) × ln(2) / 384)` 复算，与 Perl 的换算值在相对容差 `10⁻¹²` 内一致。231 份均通过，35 对同拍文件也逐对相符。两种读法共用 ExifTool 解密，只独立复核了字节位置、整数和算术。
3. 逐次表只在 11 份 Z5II 归档记录中保留附加对照列，其余留空。这些列取自 [ExposureTime][shot]、[ISO][iso]、[距离及镜位][position]、[裁切和压缩码][crop]。裁切读 Nikon 0x001b 第一个短整数，压缩读 [0x0051 内偏移 10][compression]。归档沿用[原 CC0 筛选](shift.md)。媒体样片遵循各站许可。示例没有原片、文件头、拍摄时刻、设备序列号或本机路径。

[route]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L2880-L2889
[new]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5890-L5909
[old]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5716-L5745
[gate]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5814-L5825
[position]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5925-L5955
[lens]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L2252-L2259
[crop]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1692-L1739
[compression]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12281-L12297
[boundary]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L14229-L14271
[shot]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Exif.pm#L1867-L1878
[apex]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Exif.pm#L2372-L2402
[spec]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Exif.pm#L3048-L3058
[program]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Exif.pm#L2128-L2145
[em]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Exif.pm#L2883-L2892
[iso]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Exif.pm#L2163-L2172
[cli]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/exiftool#L5253-L5272
[api]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pod#L1617-L1628
[exiv]: https://github.com/Exiv2/exiv2/blob/v0.28.7/src/nikonmn_int.cpp#L1590-L1625
[exivformula]: https://github.com/Exiv2/exiv2/blob/v0.28.7/src/nikonmn_int.cpp#L3901-L3913
[cc]: https://raw.pixls.us/getfile.php/7745/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%283%3A2%29.NEF
