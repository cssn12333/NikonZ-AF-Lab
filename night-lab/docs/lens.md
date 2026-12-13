# NIKKOR Z 24–120mm f/4 S 的镜位码能跨机身对齐吗？

**可以比较这批照片里远近的排列，暂时没有依据把镜位码差换算成同一把距离尺。** Z5II 与其他三款机身有 21 对焦距相同、能比较的记录，距离码相同的有 **0 对**。无法从这些样片估计 Z5II 相对其他机型的偏移量。

即使不换机型，单个距离码也可以对应多个镜位。Z5 的 LPB-02 和 LPB-04 同为 120 mm、AF-S、镜头固件读数 1.0.0、距离码 30073、步数码 2，镜位分别是 1432 和 1485。Z7 的 LFP-07 在相同条件下是 1676。三份都显示 8.71 m。仅凭这些记录分不出距离分档、镜头个体、机身、实际拍摄距离各自的影响。

![120 mm 下两组距离码与镜位的对应，标出加 -u 后改变的显示](../examples/lens/far.svg)

[32 份字段](../examples/lens/records.csv) · [来源与前缀散列](../examples/lens/headers.csv) · [按机型配对](../examples/lens/cross_body.csv) · [条件计数](../examples/lens/counts.csv) · [例外明细](../examples/lens/exceptions.csv) · [提取核对](../examples/lens/extraction.json) · [汇总](../examples/lens/summary.json)

## 同一张 Z5II 照片，为什么会读到 17.4 m 和 Inf？

用原版 ExifTool 13.68 读 [LF2-02 的公开 JPEG][sample]，只改变读取选项就能重现。这里的 `Inf` 是软件显示。没有独立测量能证明镜头物理上到了无穷远。

| 读取方式 | FocusDistance | LensPositionAbsolute |
|---|---:|---:|
| 默认打印 | 17.4 m | 446 |
| 加 `-u` | Inf | 446 |
| 加 `-u -n` | 17.412727688615 | 446 |

[ExifTool 参数处理][unknown]中，`-u` 打开未知标签的提取。[Nikon.pm][new] 把步数码 `FocusStepsFromInfinity` 标为未知。打开后它会参与距离显示的判断，值为 0 时打印 `Inf`。`-n` 关闭打印转换，给出按公式解出的米数。LF2-01 也来自 Z5II，焦距、AF-S、距离码 33143、宽度码 83 都和 LF2-02 相同，步数码却为 1，镜位为 694，加 `-u` 后仍显示 17.4 m。

在 231 份文件头上分别启用、关闭未知标签提取，**85 份的距离显示从有限值变为 Inf**，其中原有图库 51 份、CC0 归档 27 份、新增镜头样片 7 份。两次提取的距离码、数值换算及镜位码逐份相同。这里按文件计数，包含 35 对 JPEG 与 NEF 同拍文件。该结果只说明这个版本在这些输入上的表现。没有测试其他软件或相机屏幕。

另用已核对整文件散列的 [CC0 原片 6885](shift.md) 测试原版命令行，默认显示 26002 m，加 `-u` 后显示 Inf，镜位码均为 18。这里用 Zf 和另一款镜头检查读取行为，不将它加入 24–120 mm 的镜位比较。这个完整 NEF 也能复现，排除了必须截短文件才会出现这一现象的解释。

### 几个同名或相近的字段

从 Nikon MakerNote 的 0x0098 取得 LensData，以下偏移从该块开头按零起算。[三个版本 0800、0801、0802 使用同一张解析表][dispatch]。偏移及解释来自固定版本的开源提取器，未取得尼康对这些内部字段的标定资料。

| 字段 | 这次如何使用 |
|---|---|
| [0x0b FocusDistance][old] | 旧数据分支，按 `0.01 × 10^(值/40)` 换算。231 份均未提取到这一项。遇到同名项须查组和 ID。 |
| [0x4e FocusDistance][new] | 231 份各有一个。16 位无符号整数 D。Perl API 的 Raw 已是 D/256，乘回 256 后要求为整数，再核对换算值 `2^((D/256 − 80)/12)` 米。D、米数和显示文本不能算三项独立测距。 |
| 0x58 FocusStepsFromInfinity | 8 位步数码。进入比较的 25 份里，11 种步数码与 11 种距离码一一对应。此处不拿步数当独立的真实距离。 |
| 0x5a LensPositionAbsolute | 32 位有符号镜位码 P，保留负值。7 份加 `-u` 后显示 Inf 的记录中，6 份 P 仍为正，仅用正负号过滤会漏掉它们。 |
| 0x4c FocusDistanceRangeWidth 与 0x56 LensDriveEnd | 也标为未知。提取器会在宽度为零时把后者判成 Inf。本批有 5 份步数为零但后者为 No，另有 2 份步数为 1 但后者为 Inf。不能互相替用。该偏移与[另一个 MakerNote 条目 0x0056](burst56.md)分属两层。 |
| 其他距离项 | 231 份均未提取到 [Nikon ManualFocusDistance][manual] 或 EXIF SubjectDistance。SubjectDistanceRange 全是 0，显示 Unknown。 |

## 样片怎样选

2026-12-13 先检查[已有的 154 份](gallery.md)和 [45 份 CC0 归档](shift.md)，均未发现目标镜头。核对前者已知的 35 对同拍文件，这次检查的镜头字段也都相同。再从公开原片链接选取少量 JPEG，仅保留至首个 Exif APP1 末尾的 65,538 字节。按页面标注在每种机型取前 2 份 24 mm、前 3 份 120 mm，另取 32–38 和 80–90 mm 区间的样片。本地编号按各页的候选链接独立排列，其中 LFP 仅计扩展名为大写 `.JPG` 的原片入口。编号不能表示时间先后。未下载整套图库或 RAW 压缩包。

| 来源 | 机型与固件读数 | LensData | 文件数 |
|---|---|---|---:|
| [Photography Blog，LPB][pb] | Z5，01.10.e0 | 0801 | 11 |
| [Fotopolis 镜头样片，LFP][fp] | Z7，03.40.b0 | 0801 | 6 |
| [同一镜头样片页，LFP][fp] | Z9，01.00.k0 | 0802 | 7 |
| [Fotopolis 机身样片，LF2][f2] | Z5II，01.00.d1 | 0802 | 8 |

LF2 页面在防抖段写 24–120，样片说明又写 24–105。纳入的 8 份文件头都写有 `NIKKOR Z 24-120mm f/4 S`，与其余 24 份的镜头名、[LensID 31][id]、卡口码 0 和镜头固件读数 1.0.0 相同。能确认同型号，不能确认是同一支实物。缺少不同镜头版本及同型号机身不同固件的对照。

**没有恰好 35 或 85 mm 的记录。** 35 附近实际为 33.5、34、37、38 mm，85 附近为 80、81、82、84、86、89 mm。LPB-34 页面写 33，EXIF 写 33.5，LensData 写 33。LFP-10 页面写 90，两处文件字段都为 89。配对要求 EXIF 与 LensData 两列分别相等。不能以相近焦段代替 35 或 85 mm 的实拍，更不能外推到美科、唯卓仕定焦镜头。

定焦镜头这里只核对了厂商命名。[美科的产品页](https://meikeglobal.com/products/3518proz)标题带 Pro，同页的版本表把型号简写为 35mm F1.8 Z mount。仅凭少了 Pro 几个字不能确定是另一代。[唯卓仕的 Z 口页面](https://viltrox.com/pages/af-85-1-8-z)列为 AF 85/1.8 Z，另有 [AF 85/1.8 FE II](https://viltrox.com/pages/af-85-1-8-fe-ii-1)。不能把 FE 的 II 后缀直接套到 Z 口。记录实拍时以镜身全称、卡口和相机实际读数为准，这里未确认个人镜头版本。

## 怎样检验对齐

在读取新增样片的距离和镜位前，先写下主比较规则，[汇总](../examples/lens/summary.json)保留本地方案 SHA-256。这是小样本探索。主比较只取自动对焦、步数码大于 0、P 大于 0 的 25 份。每对只计一次。若 D 不同，预期 D 越大、P 越小。D 或 P 相同分别记账。没有按照片顺序推断镜头运动。

| 比较条件 | 对数 | D 和 P 方向相反 | 同向反例 | 同 D 异 P |
|---|---:|---:|---:|---:|
| 同机型、机身固件、LensData 版本和焦距 | 6 | 4 | 0 | 2 |
| 只放宽焦距 | 73 | 67 | 0 | 6 |
| 换机型，焦距相同，机身固件与 LensData 版本可随之变化 | 38 | 35 | 0 | 3 |

三组均无同 P 异 D 或两码全相同的配对。另有 183 对同时换机型和焦距，单列为 mixed。每份照片可以出现在多对里，不能把这些数当作独立试验次数。在 D 不同的配对里没看到同向反例。这只支持本批记录内部的远近次序，不能据此认定所有焦段共用一条标定曲线。

- 同焦距跨机型的三个同码对都来自 Z5 与 Z7。两对共享同一份 LFP-07，另一对是 24 mm、步数码 1、宽度码 0。涉及 Z5II 的 21 对都缺少同码对照。
- 同机型换焦距也会看到同码异位。Z5 在 34 mm 和 120 mm 同为 AF-S、距离码 30073，镜位分别为 2066 和 1432、1485。此例不能单独证明变焦造成了差异。
- 另做两项敏感性检查。要求对焦模式也一致时，固定条件只剩 4 对，仍有 1 对同码异位。去掉 LensDriveEnd 为 Inf 的记录后，跨机型同焦距剩 28 对，其中 2 对同码异位。两项检查分开运行。

**实拍时先固定同一支镜头、同一机身和焦距。** 同步留存 D、步数码、P 和读取选项。要跨机身比较，在 35 与 85 mm 分开拍同一固定目标，从机身焦平面标记量距，从近、远两个方向重复合焦并独立判清晰。先量出同机重复时的波动，再判断换机后是否多出稳定偏差。不要把[Z8 实验的另一种编码](z8-direction.md)或本表的码差直接用作失焦门槛。

## 离线复算

在 `night-lab` 下运行。第一条只需 Python 3.10 及以上和随包字段表，输出配对表、汇总与图。第二条用未改动的 ExifTool 13.68 Perl 发行包重新读取本机头部。两个旧样本目录参数可分别省略。选择新的输出目录。字段表里的 `default_display` 是默认打印，`distance_display` 是开启未知标签后的打印。

~~~powershell
python -B -m afnight.lens_audit --out ../private/night/lens-audit/replay-new
python -B -m afnight.lens_audit --source-dir ../private/night/lens-audit/heads --gallery-dir ../private/night/gallery/long --shift-dir ../private/night/shift/headers --exiftool ../private/tools/Image-ExifTool-13.68/exiftool --out ../private/night/lens-audit/audit-new
python -B -m unittest discover -s tests -p test_lens_audit.py -v
~~~

[提取代码](../afnight/lens_extract.py)只读固定清单内的本地文件。按清单命名，在有权使用样片的前提下提供相应原片或足长前缀。逐份核对前缀 SHA-256、TIFF、ExifIFD、Nikon Type 3 和 108 字节的 0x0098 块。JPEG 只将 APP1 内 TIFF 交给 Perl，NEF 直接传前缀。块边界与版本另行解析，解密及字段换算仍依赖同一套 ExifTool。[提取报告](../examples/lens/extraction.json)列明截短和其他字段的警告，出现未知警告、重复字段、其他距离来源或数值不符时停止。公开表不含原照片、原始头部、序列号、姓名或地点。

为排除截到 APP1 末尾对 JPEG 识别的影响，另取 LF2-02 前 131,072 字节，核对前 65,538 字节一致后，直接送入原版命令行程序，重现上面的三种结果。长前缀 SHA-256 为 `7f4ee60e779eddc38988dcf665b2ed2f1e26d0ceb79bf1ea0b0ee84b8e71c7df`。该复核不另计样本。[测试](../tests/test_lens_audit.py)在本机 `../private/night/lens-audit/check/LF2-02.jpg` 可用时执行这一项，另在 `../private/night/shift/full/6885.NEF` 可用时核验完整 NEF。没有本地原片、前缀或相应工具时跳过对应的提取测试，仍可离线核对[配对计算](../afnight/lens_audit.py)。

[pb]: https://www.photographyblog.com/reviews/nikon_z_24_120mm_f4_s_review/sample_images
[fp]: https://www.fotopolis.pl/testy/obiektywy/35482-nikkor-z-24-120-mm-f-4-s-zdjecia-przykladowe
[f2]: https://www.fotopolis.pl/testy/aparaty/38556-nikon-z5ii-pierwsze-wrazenia-i-zdjecia-przykladowe-raw
[sample]: https://www.fotopolis.pl/images/3/9/7/240397-DSC_0305.JPG
[unknown]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/exiftool#L1308-L1312
[manual]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L2260-L2263
[dispatch]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L2880-L2889
[old]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5716-L5761
[id]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5814-L5890
[new]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5918-L5956
