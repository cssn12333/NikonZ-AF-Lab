# Z5II 的 299 格对焦点怎样落在不同画幅上

[打开离线叠加图](../examples/z5/map.html) · [原始字段夹具](../examples/z5/fixtures.json) · [汇总表](../examples/z5/summary.csv) · [英文复核草稿，尚未发送](../examples/z5/issue-draft.md)

## 先看哪一张

先看 **7740 的 M12**。这份 1:1 裁切样本在位图中记录了 M12。把三种公开公式都放在 4032×4032 画布上，Focus Points 完整画布假设给出 (2016, 3744)，NFView 给出 (2016, 3732)，digiKam 给出 (2021.42, 4626.58)。最后一个中心越过图像底边约 595 像素。若换成 DX 样本，三种公式往往很接近。

这是可以复核的**源码投影差异**。已做了字节解析和坐标运算，未在三个应用的最终界面比对原图，也没有机内回放或 NX Studio 的位置真值。没有证据判定哪套映射准确。仅研究多点位图，不把结论推广到直接记录人眼坐标的照片。

## 证据和范围

[raw.pixls.us 样本库](https://raw.pixls.us/) 的 [公开清单](https://raw.pixls.us/json/getrepository.php?set=all) 在查询时列出 11 份 NIKON Z5_2 样本，上传日期 2025-04-27，许可均为 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。样本 ID 为 7735–7738 和 7740–7746。夹具保留各自的原片链接、库方提供的整文件 SHA-256、实读的 80 字节 AFInfo2 块及其独立 SHA-256、裁切、方向和少量允许字段。无原图像素、缩略图、拍摄时间、机身序列号和地点。

第一轮的 `private/data/z5` 仅含保留到 MakerNote 末尾的文件头。第二轮从样本库取得 11 个完整文件，另存 `private/work/rawcheck`，逐个重算 `archive_nef_sha256` 对照清单，再对照 `af_info2_sha256`、字段和预览大小。11 份均通过两轮检查。[照片叠加页生成说明](z5-overlay.md)给出了复现办法。候选发布包仅含最小字段样例，未打包 NEF、头部或照片。

- 11 份均为 Z5II 机身固件记录 01.00.d1、NIKKOR Z 24–70mm f/4 S，24 mm，镜头固件字段 1.0.1。格式覆盖 HE、HE★ 和无损压缩。样本不含待测的三支镜头。
- 全部为 AF-A、自动区域、Hybrid、方向 1、`AFCoordinatesAvailable=0`、`FocusResult=1`。未记录直接坐标，不知道 AF-A 实际选中了哪一种伺服方式。不能计算 AF-C 命中率或断言图像清晰。
- 9 份记录的 `FocusDistance` 数值相同，约 10.00008 m，`LensPositionAbsolute` 却有 14、15、16、18、19、23、28 七种值。两列均由 ExifTool 解码，未独立标定实际物距、镜组位置或曝光同步。
- 独立解析 TIFF 的 IFD0、ExifIFD、Nikon Type 3 和标签 0x00B7，严格检查机型、版本和长度。在 11 份实读头中，点名列表与现场 ExifTool 13.68 及先前 TSV 逐项一致。共 287 条点记录，覆盖 65 个不同格点。相同格点跨文件会重复出现。

## 怎样复核

使用 Python 3.13，在仓库根目录运行。第一条命令只读随附夹具，第二条运行单元测试。第三条可选，适合已有本地文件头和 ExifTool 13.68 的工作目录。

```powershell
python -m aflab.z5 --out ../private/outputs/z5
python -m unittest discover -s tests -p 'test_z5*.py' -v
python -m aflab.z5 --out ../private/outputs/z5 --source-dir ../private/data/z5 --exiftool ../private/tools/Image-ExifTool-13.68/exiftool
```

`--source-dir` 仅读取上述 11 个 ID 命名的文件，如 `7745.NEF`，独立读取时上限为每份前 1 MiB。只支持本批小端 TIFF 和已知 80 字节布局。指定 `--exiftool` 后还会用本地 Perl 脚本或 Windows 可执行文件逐字段复验，包括工具版本号。关闭用户 ExifTool 配置。默认不联网、不读取个人照片、不改变源文件。

输出为每文件一行的 `frames.csv`、每个置位点一行的 `points.csv`、分画幅的 `summary.csv`，以及纯本地 HTML/SVG 的 `map.html`。表中坐标为方向校正后的连续中心位置，原点在左上边界。超出画布也保留数值。中心落在外面不一定意味着整个矩形都不可见。

## 位图和证据等级

[ExifTool 的 Nikon 040x 分支](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4923-L5070) 与[格点表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1652-L1669)是对照依据。以下偏移均从 AFInfo2 的第一个字节起，按零基计数。

| 偏移 | 解释和限制 |
|---|---|
| 0–3、4、5、7 | 0402、测量方式、区域模式、是否直接记录坐标。在本机型只对自动区域 197 或 3D 207 且标志为 0 的记录拆位图。3D 只做了构造测试。 |
| 10–47 | 38 字节，字节内从低位开始。索引 i = 23r + c，行 r = 0…12 对应 A…M，列 c = 0…22 对应 1…23。末尾 5 位出现非零时拒绝把它解为格点。 |
| 62–73、74 | 六个几何字段在这组样本全为零。74 是最近一次 AF 操作的结果。直接坐标、失焦、竖拍等实际记录仍需补充。 |
| 8–9 与 76–77 | **待验证观察**。两个小端无符号数在 11 份记录中都相等。试作零基格点编号时有 10 份落入位图。7742 记录 149，对应 G12，位图却没有 G12。不要用其补点、指定主点或改写位图。 |

例如 7745 的 H8 对应索引 168，位于块偏移 31 的最低位。另有单元测试逐个构造 299 个单点掩码，验证首尾、跨行和方向变换。构造数据没有计入实读样本数。

## 坐标模型和裁切

依照[尼康 Z5II 大尺寸输出规格](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/specifications_379.html)选取统一比较画布。本批完整 NEF 中的 `JpgFromRaw` 全部与表内尺寸一致。其他预览、缩图和界面显示区域需要另行测量。以下 r、c 为零基行列，W、H 为输出图宽高。参考列只用于取差值。相邻样本未必拍摄同一场景。

| 画幅 | CropHiSpeed 记录的裁切尺寸和起点 | 比较用 W×H | 文件数 | 点记录数 / 不同格点 | NFView 中位差 | digiKam 中位差 | digiKam 中心越界次数 |
|---|---|---|---:|---:|---:|---:|---:|
| FX | 6064×4040，0,0 | 6048×4032 | 3 | 64 / 39 | 10.00 | 524.71 | 0 |
| DX | 4000×2672，1032,684 | 3984×2656 | 3 | 66 / 31 | 10.77 | 6.23 | 0 |
| 1:1 | 4048×4040，1008,0 | 4032×4032 | 3 | 102 / 42 | 165.35 | 445.96 | 16 |
| 16:9 | 6064×3416，0,312 | 6048×3400 | 2 | 55 / 43 | 97.66 | 288.26 | 0 |

每条置位记录计算相对于 `fp_full` 的二维欧氏距离，以该画幅像素为单位，组内取中位数。四组的像素比例不同。1:1 的 16 次越界来自 7740 的 11 个点与 7744 的 5 个点，集中在 L、M 两行。表内没有测量误差或显著性意义。

1. [Focus Points v3.6 映射表](https://github.com/FocusPointsLrC/Focus-Points/blob/v3.6/focuspoints.lrplugin/focus_points/nikon/nikon%20z5_2.txt) 的 299 个中心均符合 x = 208 + 256c、y = 288 + 288r。[插件源码](https://github.com/FocusPointsLrC/Focus-Points/blob/v3.6/focuspoints.lrplugin/NikonDelegates.lua#L284-L293)先按 Lightroom 传入尺寸缩放，[再减去原始画幅与裁切尺寸之差的一半](https://github.com/FocusPointsLrC/Focus-Points/blob/v3.6/focuspoints.lrplugin/NikonDelegates.lua#L424-L445)。`fp_full` 假设传入完整 6048×4032，`fp_output` 假设传入 W×H。后一种在 DX 会造成额外缩放。这里尚不知不同 Lightroom 版本和文件类型传入哪种尺寸。图仅展示前者。
2. [NFView 332209d](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L280-L431) 从 (3024,2016) 起按每列 260、每行 286 换算。以大尺寸输出模拟预览时，只有 DX 满足宽高比率都在 0.55–0.85 的条件，此时减去 (1032,688)。其他画幅分别按宽、高缩放。这里取裁边前中心，软件会裁矩形。参见其[构造测试](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/tests/test_core.py#L166-L219)。
3. [digiKam 9.2.0 源码](https://invent.kde.org/graphics/digikam/-/blob/v9.2.0/core/libs/metadataengine/focuspoint/focuspoints_extractor_nikon.cpp#L93-151) 对 Z5II 多点分支给出的中心为 W × (c/15.5 − 1/4.8)、H × (r/9.3 − 1/7)。本研究仅用该公式，无渲染变换。DX 差值较小，值得检验是否依赖画幅。原 [KDE #511622](https://bugs.kde.org/show_bug.cgi?id=511622#c6) 已关闭，反馈涉及约 10 MP 图像，不能据此认定常数来源。

额外控制是同名 H8。7745 FX 上三模型的横坐标依次约为 2000、1984、1471。7737 DX 上则为 968、952、969。表格纵向的 684 和 688 也说明原始数据边缘与输出画面不能混用。方向 2–8 仅有合成测试，真实竖幅的软件预旋转尚未核对。

## 建议的实机复核

拿同一张完整的 7740 和 7744，对照上述标记与 NX Studio 的多点回放。另取 7745 和 7737，核对 H8 在画面中的归一化位置。记录源文件、软件版本、预览尺寸、方向和实际显示的图像边界，扣除黑边后再比坐标。若缺少完整原片，可用本人 Z5II 在自动区域、关闭主体侦测下拍摄多个边缘纹理目标，保留同拍 NEF/JPEG 及机内回放。先检查确实走位图分支，分别采 FX、DX、1:1、16:9 和竖拍。只在同一张图上比较坐标，另设独立的清晰度盲评。上游复核材料可先附 CC0 字段夹具和对照图，作者尚未收到任何消息。
