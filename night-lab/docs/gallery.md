# 从 AF-A 走到 AF-C，119 次公开 Z5II 拍摄能核验什么

**确实存在可以直接核验的 Z5II AF-C 样本。** Optyczne 的三张 180 mm 样片都带 0402 对焦数据、直接坐标、AF-C、上次结果码和连拍起始记录。它们来自不同趟，适合做字段解析回归，不够计算跟焦命中率。

[样本索引](../examples/gallery/headers.csv) · [按条件计数](../examples/gallery/groups.csv) · [三条 AF-C 对照](../examples/gallery/afc.csv) · [汇总](../examples/gallery/summary.json) · [检验程序](../afnight/gallery.py)

## 取样与去重

检索于 2026-12-13。选择提供原始样片入口、能读到 Z5II MakerNote 的三个评测页面。第一阶段 raw.pixls.us 那 11 份 AF-A 数据是独立的另一批，不并入本表。另筛查[尼康日本样片](https://nij.nikon.com/products/lineup/mirrorless/z5_2/sample.html)七个 JPEG 前缀，未取得所需 Nikon 块，未纳入。

| 来源 | JPEG | NEF | 核对后拍摄数 | 可查内容 |
|---|---:|---:|---:|---|
| [Photography Blog](https://www.photographyblog.com/reviews/nikon_z5_ii_review)，PB | 29 | 29 | 29 | 自动区域，直坐标和位图两种分支，含 6 次竖拍 |
| [dkamera](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html)，DK 与 DKP | 24 | 6 | 24 | 单点和宽区域 S。同序号的普通 JPEG 与配对 JPEG 必须分开 |
| [Optyczne](https://www.optyczne.pl/513.10-Test_aparatu-Nikon_Z5_II.html)，OP | 66 | 0 | 66 | 多支镜头，AF-S、AF-C、手动对焦 |
| 合计 | 119 | 35 | 119 | 共 154 份可读文件，35 对同拍文件 |

JPEG 取开头 262,144 字节，NEF 取 294,912 字节。读取、散列和比较的是指定长度的文件头。NEF 前缀并不包含所有预览或 RAW 数据，ExifTool 可能报告读取文件后部失败。检验另沿 TIFF/ExifIFD、Nikon Type 3 和嵌入 IFD 解析，要求目标 MakerNote、80 字节 AFInfo2、16 字节 0x0056 等完整、无重复字段且没有越界。三份异常记录另从完整原片读取确认。原图和文件头均未放进候选包。

只在同一来源内配同拍文件。35 对均核对机型、快门计数、含小数拍摄时刻、镜头、焦距、方向、位置码、距离、对焦模式和拍摄方式。每对的完整 AFInfo2 和 0x0056 块逐字节相同。DKP-04.jpg 对应 DK-04.nef，DK-04.jpg 是另一次拍摄。计数按一次曝光保留一份。拍摄数不能理解为独立随机抽样数。

## 三张 AF-C 是怎样确认的

同为 01.00.d1、NIKKOR Z 70–180 mm f/2.8，180 mm 全开，Wide (L)，测量方式代码 2，方向正常。记录坐标画布 6048 × 4032。起始号和帧号由 0x0056 独立拆解，并逐一对照 ExifTool。

| 拍摄 | 趟起始号 | 趟内帧号 | 中心 x, y | 宽 × 高 | 镜头位置码 |
|---|---:|---:|---|---|---:|
| OP-34 | 3261 | 1 | 2991, 2256 | 266 × 266 | 5314 |
| OP-35 | 3302 | 6 | 3247, 2240 | 316 × 316 | 5303 |
| OP-36 | 3530 | 2 | 2381, 2140 | 314 × 316 | 5182 |

三个文件的名称编号均符合“起始号 + 趟内帧号 − 1”，且三次的起始号各异。前两张的解码距离均约 3.13 m，位置码差 11。拍摄间运动、测量时刻和镜头状态未知，不能拿这个差去套 Z8 实验的码差阈值。宽区域模式记录尺寸也会变化，不能只按模式名填一个固定框。没有证据表明每个矩形都对应人眼或某一类主体。

## 哪些字段最容易误读

1. **119 次里，103 次 AF-S、3 次 AF-C、13 次手动。** 87 次有直接坐标，32 次记录位图。即使同为自动区域，PB-29 直接记录坐标，其余 PB 样本使用位图。应先看标志位。单点坐标的独立检验见[格距报告](lattice.md)。
2. **119 次上次结果码均为 1。** 其中有 13 次手动对焦。按[ExifTool 的说明](https://github.com/exiftool/exiftool/blob/3d7a0538324e9b04aa8930201b007009491321d2/lib/Image/ExifTool/Nikon.pm#L5059-L5066)，手动时涉及对焦指示，自动时对应上一次操作。没有结果码 0、曝光同步绿框、独立目标标签或完整连拍。不能估算结果码的灵敏度、误报率、准确率或清晰率。
3. **27 次带连拍起始记录，去重前共 33 份。** 原版 ExifTool 在其中三份文件、两次拍摄漏报。原因与[低字节为 0](burst56.md)有关。若按原版连拍字段是否存在来筛选，真实样本也会丢失。
4. **偏移 12 语义有疑问。** 全部 27 次在位标记为 1，另外 92 次均为 0，与 ShootingMode 的连续位在本批完全重合。三个 AF-C JPEG 也显示 PixelShiftActive=Yes。[尼康 Z5II 像素位移说明](https://onlinemanual.nikonimglib.com/z5II/en/psm_pixel_shift_shooting_162.html)规定该功能固定为 RAW，自动对焦时固定 AF-S。此处存在可复核的冲突。不能据此把偏移 12 一律改叫连拍标志，尚需真正的像素位移阳性对照。

## 本机复算

为尊重摄影者与网站，包内只放索引、短摘要和计算结果。按索引在有权使用样片的前提下，将对应原始文件或指定长度前缀放到独立目录，采用索引第一列的名字。OP 编号是链接按路径排序后的本地索引。代码不请求网络，也不读取其他拍摄目录。文件头 SHA-256 与索引不符即停止。供工具核对的本机目录另有七份未纳入的尼康样片前缀。

~~~powershell
python -B -m afnight.gallery --source-dir ../private/night/gallery/long --exiftool ../private/tools/Image-ExifTool-13.68/exiftool --out ../private/night/verify-gallery
~~~

本机如需复查试验副本，再加 `--compare ../private/night/gallery/exiftool-local/exiftool` 并使用新输出目录。未加时输出中 `alternative_checked` 为 0。复算所选字段不包含序列号、地址、图像内容和人脸识别结果。程序在内存中核对时间和快门计数，结果表不写这两项。仅覆盖指定批次。Z5II 不同固件、镜头及其他厂商软件导出文件均需独立核对。
