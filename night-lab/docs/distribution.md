# 哪些材料适合先交给维护者

原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。本仓库已公开，尚未向上游提交问题或补丁。保留了首版[来源与复用说明](../../af-lab/docs/reuse.md)。下面按复核成本排列。先让维护者用合成输入或可追溯的公开文件复现，再讨论改动。单独转发细表或上游片段时，请保留相应的来源与许可说明。

[许可全文、适用范围与引用示例](https://github.com/cssn12333/NikonZ-AF-Lab/blob/main/RIGHTS.md)

## 可单独核对的六个包

以下压缩包与完整研究包平级存放，可以分别使用。为避免依赖包外路径，表内链接指向本项目中的对应研究。

|独立文件|最小问题或材料|还需要什么|
|---|---|---|
|Nikon-Burst56-Reproducer-v1.zip|[ExifTool 连拍字段](burst56.md)。偏移 4 的低字节为零时五项字段可能一起消失。273 个合成例、18 项附加检查、一行候选改法和[英文报告](../examples/burst56/report.md)。|独立副本上的原版与改后版。先核对最新上游是否仍有问题，避免承诺写入路径也受测。|
|Nikon-AFInfo0402-Reproducer-v1.zip|[AFInfo 0402](afcompat.md)。Exiv2 0.28.9 保留原块。合成块仅换机型，ExifTool 13.68 给出 A23 或 B2。真实 Z50II 的 9 份为矩形记录。附 545 个合成结果与 27 条完整文件对照。|本地装 Exiv2 和 ExifTool。完整文件不随包提供。应保留无法解释的原块和机型分支。|
|Nikon-FocusDistance-Reproducer-v1.zip|[距离显示规则](infinity.md)。读取选项变化会把同一张照片显示成很大的米数或无穷远。|命令行和 Perl API 在同一选项下相符。改变 `-u` 会影响显示，先询问显示约定。|
|Nikon-NEF-Dither-Reproducer-v1.1.zip|[解码器逐点差异](../examples/rows/dither.md)。在已测 Nikon 无损路径上重建确定性的低位扰动。|按说明自行准备合法取得的原片和匹配版本。保留原数值用途与显示用途之分。|
|Nikon-Row12-CC0-v1.1.zip|[蓝位每 12 行的特征](rows.md)。只用 CC0 清单内文件，含协议、行统计、坐标和来源。|查清裁切、行号基准及独立机型。另读[并列项勘误](row-ties.md)。没有证据据此修改相位行位置。|
|NikonZ-Focus-Transfer-Reproducer-v1.zip|[速度、测距误差与预测](transfer.md)。25 场、5,010 段模型重放，另有[前 12 张独立复算](transfer-prefix.md)。|读表仅需 Python、NumPy，交互页无需安装。完整重放另取 Hermes 原档。|

**两只 RAW 小包请选 v1.1。** 首次存档的 v1 保留用于核查历史。v1.1 保留原始算法与表，在顶层另附 `strict.py`、输入散列和 `strict-counts.csv`。蓝位 H1 严格同向比例请读 `strict_pct`。对 7 份 rawpy 和 11 份 dnglab 解码结果做了整数复算，详见[并列项勘误](row-ties.md)。在完整目录里运行解码或距离工具时，从 `night-lab` 用 `python -B -m afnight.raw_dither` 或 `python -B -m afnight.infinity` 加上各示例参数。小包里的脚本则与说明同目录。

**先投哪一项。** 连拍字段有明确输入、失败表现、原版与改动对照和现成测试。建议先整理这一个问题。可先分发无照片的合成复现描述，复核上游许可和补丁上下文后再决定提交内容。其余候选多数是在询问字段语义、实现边界或数据能支持的结论。

## 原始资料与派生资料分开管理

- 发布目录只挑程序、设计、试验参数、合成演示、必要的派生数值和可追溯的来源。`private`、`outputs`、真实盲评网页、原始 JSON、照片、录像、下载的文件头、缩略图、鸟类输入、轨迹、运动核、MAT 文件、第三方二进制、模型权重、固件和账号信息都应留在本地。这里的“原始 JSON”指个人盲评和外部原始数据，候选包中的方案、汇总和人工合成演示另行核对。
- 拆分数据表时要看列。场次、原表行号、公开图号、文件散列、坐标、原文件名与拍摄顺序可能足以重新对应到来源。尤其应复查 `z8-policy/signals.csv`、`z8-confounds/repeat.csv`、`gallery/headers.csv`、`lens/headers.csv` 及逐图评分。不能把它们统称为匿名统计。必要时先只发布聚合表与本地复算方法。
- 首版盲评页的 PNG、三卡演示内的 JPEG 和两份眼位练习中的 SVG 是合成内容。从真实照片生成的同名网页则可能包含照片像素。另查压缩表、文本内嵌图、文件名、序列号、精确时间、定位信息和自由文本。不要只过滤文件扩展名。
- 合格的精简包还要重新解压验证命令、散列、离线页面和本地链接。不要在发布目录里运行真实盲评或保留用户试拍。第三方条款适用于各自的材料，以下是来源核查笔记，不替代具体发布场景的授权核对。

## 研究资料的署名和改动

### 行人、主体和连拍

- Forschungszentrum Jülich、University of Wuppertal、Cologne University、Armin Seyfried、Sina Feldmann、Stefan Holl、Tobias Rupprecht、Andreas Winkens（2009），[Unidirectional flow, open boundary condition, 2D](https://doi.org/10.34735/ped.2009.14)，BMBF 项目 Hermes。[数据登记](https://api.datacite.org/dois/10.34735/ped.2009.14)与[实验页](https://ped.fz-juelich.de/da/doku.php?id=corridor3)。本项目按门线截段，重设虚拟相机位置、测距和控制条件，输出派生计数与抽样记录。网页的通用许可是否覆盖下载档案待确认。未复制逐时 XY、TXT、录像和原 ZIP。
- Forschungszentrum Jülich、University of Wuppertal、Stefan Holl、Maik Boltes、Wolfgang Mehner、Armin Seyfried（2013），[Corridor, unidirectional flow](https://doi.org/10.34735/ped.2013.6)，BaSiGo 项目。另抽五场转轴、截段、重放，保留[逐场汇总与日期字段差异](transfer-site.md)。此批不在六个小包中，原始轨迹不随完整包提供。
- Tony-Liu217，[Z8 数据 4.24_official，提交 3e77842](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/tree/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official)。[仓库许可](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/LICENSE)为 GPL v3。未在该数据目录确认另行许可。复算 34 趟 1,651 帧的配对、方向、预警和跳帧规则。未附上游原表。
- © 2026 forest-bird-af contributors，[固定版许可](https://github.com/aoyukkk/forest-bird-af/blob/e448bc11ad3d65b71c721482e33cc94fafb5ab5b/LICENSE)。代码 Apache-2.0，文档、标注规范与元数据为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本项目筛选记录、重算候选位置与标注的几何覆盖，另以局部裁片做扰动及评分。图像请另查[难例使用范围](https://github.com/aoyukkk/forest-bird-af/blob/e448bc11ad3d65b71c721482e33cc94fafb5ab5b/data/community-2026-10-24/README.zh-CN.md#使用范围)及[另一组图像来源](https://github.com/aoyukkk/forest-bird-af/blob/e448bc11ad3d65b71c721482e33cc94fafb5ab5b/benchmark/1000/README.zh-CN.md)，其中含 [NABirds](https://dl.allaboutbirds.org/nabirds)。不能把元数据的许可套给照片。

### 光学、成像和运动

- Joe Knapper（2021），[University of Bath Research Data Archive](https://doi.org/10.15125/BATH-01063)。[逐文件说明](https://researchdata.bath.ac.uk/1063/)列出 USAF.zip 的 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可，权利人为 University of Bath。只用分辨率标靶，转灰度、裁片、缩放并重算清晰度和退化指标。未复制另有许可的笔记本。
- Said Pertuz、Domenec Puig、Miguel Angel Garcia，[Analysis of focus measure operators for shape-from-focus](https://doi.org/10.1016/j.patcog.2012.11.011)。[CVIA 数据](https://sites.google.com/view/cvia/downloads)另提供 Sony 焦栈。本项目重算尺度和局部清晰度，原图再分发授权未确认。勿与 Bath 资料合并授权。
- Anat Levin、Yair Weiss、Frédo Durand、William T. Freeman，[Understanding and evaluating blind deconvolution algorithms](https://people.csail.mit.edu/billf/papers/deconvLevinEtalCVPR09.pdf#page=6)，CVPR 2009。[作者页](https://webee.technion.ac.il/people/anat.levin/)。重算八次实测运动曝光的局部反例并转换运动核用于三卡模拟。未附原图、运动核数组或 MAT。
- Daisuke Iwai、Hidetoshi Izawa、Kenji Kashima、Tatsuyuki Ueda、Kosuke Sato（2019），[Speeded-Up Focus Control of Electrically Tunable Lens by Sparse Optimization](https://doi.org/10.1038/s41598-019-48900-z)，图 1b。© The Author(s) 2019。重新读图、抽取时间相位并重绘。读图衍生材料保留 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 和[目录说明](../examples/timing_external/README.md)。1,440 行是多次读图生成的数值，不能称为作者原始采样表。

### 实拍文件、软件和工具

- [raw.pixls.us](https://raw.pixls.us/) 各记录贡献者。按[公开索引](https://raw.pixls.us/json/getrepository.php?set=all)核对本次四份指定清单中去重的 46 个 ID，均标为 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。范围为 `shift/catalog.csv`、`rows/refs.csv`、`afcompat/sources.csv` 中的档案站记录和首版 Z5 样例清单。保留档案 ID 和散列。其余来源另计，尤其 DK-04、DK-06、PB-01、PB-02 均为媒体图。
- 评测样片来自 Mark Goldstein / [Photography Blog](https://www.photographyblog.com/reviews/nikon_z5_ii_review)、[dkamera.de Redaktion](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html)、Maciej Latałło / [Optyczne.pl](https://www.optyczne.pl/513.10-Test_aparatu-Nikon_Z5_II.html)、Krzysztof Mularczyk 和 Maciej Luśtyk / [Fotopolis.pl](https://www.fotopolis.pl/testy/aparaty/38556-nikon-z5ii-pierwsze-wrazenia-i-zdjecia-przykladowe-raw)。记录了文章署名，未据此判断每张照片的权属。核对[德站说明](https://www.dkamera.de/impressum/)和[波兰站条款](https://www.fotopolis.pl/regulamin)，另查各原页面限制。保留文章链接和必要数值，单独复查直链和逐文件表。外部评测的合成算例也不代表原评测机构的逐帧记录。
- [Raspberry Pi libcamera 固定版本](https://github.com/raspberrypi/libcamera/tree/9fe1678b8ad5fbae875942b55b58ade23014194c)，[AF 控制器](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp) © 2022–2023 Raspberry Pi Ltd，BSD-2-Clause。保留合成输入与调用结果，未附原控制器、调参文件、固件或二进制。其他目录许可见[上游说明](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/COPYING.rst#L18-L27)。
- `burst56/presence.patch` 是针对 ExifTool 13.68 的一行候选修改，含六行原文件上下文，© 2003–2026 Phil Harvey。[上游许可声明](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/README#L159-L164)采用与 Perl 相同的条款，涉及 Perl Artistic License 或 GPL。保留版本、作者和改动说明，分发前另核许可及所需附带材料。没有替换本机正在使用的 ExifTool。
- [Exiv2](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9)、[digiKam](https://invent.kde.org/graphics/digikam/-/blob/f0da8c84a1812e213d5850f8d4a530df0940de4c/core/libs/metadataengine/focuspoint/focuspoints_extractor_nikon.cpp#L93-151)、[Sift](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/Cargo.toml#L5-L8)、[NFView](overlay-audit.md)等工具的源码位置和版本见各自报告。第三方安装包和原始仓库独立取得。视频与讨论保留[逐期引用和限定](../../af-lab/docs/landscape.md)，不附视频或截图。
