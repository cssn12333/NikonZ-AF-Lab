# 不看机身名称，只看一团点，每行应该放几个？

**先打开[离线点阵页](index.html)。** 默认是 OP-073 的 29 个置位。每行放 21 个或 23 个，它们都连成一团。但前者共享 45 条边，后者只有 40 条。再切到 OP-050。同一串 49 个置位，21 列排出 7 × 7 的正方形，23 列会断成两片。点击「看斜线反例」，可以看到这条判断规则怎样推错。

这是对 Nikon AFInfo2 0402 的一次补充验证。先前固定样本里 Z50II 只有九张直接坐标原片。这次另找到了六份该机身的位图文件和一份相同区域模式的矩形文件。首次比较仍以旧样本为准，新增资料单列。没有获得机内回放或尼康工坊的逐点位置真值。

## 同一模式写出了两种记录

七份 Z50II 都是公开的完整相机 JPEG。内层对焦记录均长 80 字节，版本 0402，检测码 2，区域模式 197，结果码 1。逐份查了主图、文件前 65,538 字节与早先取得的前缀、整件和记录块的散列。按文件只计一次，辅助缩略图不重复计。拍摄时刻和快门计数分别有七个不同值。

|组别|标志|实际内容|
|---|---:|---|
|首两份 OP-073、046|0|29 和 41 个点，六个几何值都是零|
|按头部发现次序追加 OP-062、050、058、066|0|34、49、42、49 个点，六个几何值都是零|
|另选 OP-029|1|AF-C，记录画布 5568 × 3712，中心 (2970, 1803)，面积框 290 × 290，没有活动点名|

所以不能凭模式 197 就认定位图有效。先读坐标可用标志，再核几何、点位和机身布局。这里六份位图恰为 AF-S。另有[只核对到文件头的 OP-054](https://pliki.optyczne.pl/NZ502/sample/DSC_0044.JPG)，AF-S、模式 197 仍是标志 1，未计入上表，也未纳入以下比较。24 份可完整读取 Exif 段的筛查头部里，未见模式 207 的位图。

来源为 [Optyczne 测试样张](https://www.optyczne.pl/509.10-Test_aparatu-Nikon_Z50_II_Zdj%C4%99cia_przyk%C5%82adowe.html)。六张位图都见于[更早的同一批发布会样张](https://www.optyczne.pl/20552-news-Nikon_Z50_II_-_zdj%C4%99cia_przyk%C5%82adowe.html)，相同图片链接没有按两个图库计。OP-046 与 050、OP-062 与 066 各有相同场景。追加四张之前已看过候选头部，先定顺序和公式，再取整图。未做盲测或跨摄影师随机抽样。

## 用邻接关系复核列数

把标志为 0、模式 197 的完整样本合在一起。Z5II 有 [raw.pixls.us](https://raw.pixls.us/) 的 11 份与 [Photography Blog](https://www.photographyblog.com/reviews/nikon_z5_ii_review) 的 2 份。Z50II 新增 6 份。原图链接、文件和记录块的 SHA-256 在[置位清单](masks.csv)。直接坐标对照在[单独清单](direct.csv)。样片、原始记录块与私人信息都未收入。

1. 统一抽取记录内偏移 10 至 47 的 304 个比特。偏移和位索引从 0 开始，字节内低位优先。输入是哪些位为 1。这里不按机型决定候选行宽，也不预设最后一行。高位有其他数据的机型不能照搬。
2. 把索引 `i` 除以候选列数 `c`，商的整数部分与余数分别作为行列。若右邻 `i+1` 仍在同一行且置位，记一条边。若下邻 `i+c` 置位，再记一条。只算这两个方向，避免重复。这一步不读点名。
3. 先比较 21 列与 23 列，再看 11 至 39 的每个整数。用另一种实现枚举所有点对，检查两点横纵距离绝对值之和是否为 1。551 个组合两种算法相同。宽度范围和规则在第一轮计算前写下。已事先知晓 [ExifTool 13.68 表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1635-L1669)对这两台机身的选择，不能声称凭照片发现了新表。

|机身|文件及置位总数|不同索引数|21 列合计边数|23 列合计边数|11 至 39 列逐张最高|
|---|---:|---:|---:|---:|---|
|Z5II|13 份，369 个|90|495|586|13 份仅 23 列最高|
|Z50II|6 份，244 个|63|406|335|6 份仅 21 列最高|

把每张的边数先除以该张点数，再对文件等权取平均，两机的最高列数不变。逐次去掉一张后，Z5II 的 23 列比 21 列仍多 76–88 条边，Z50II 的 21 列比 23 列仍多 56–66 条。两个组内逐张掩码均不重复。首两份 Z50II 的边数是 114 对 97，追加组是 292 对 238。**不能只查是否连成一团**。换用另一种列数后 Z5II 仍有 7 份、Z50II 仍有 1 份只有一团。

## 哪些结论仍不成立

- 这是挑选到的紧密多点样本。单独一个置位，所有列数都是 0 条边。取索引 0、22、44、66，本来可以是在 21 列里向右下斜走，却会被算法优先排成 22 列的直线。不能把 19 份吻合率宣传成未知相机的检测准确率。
- 列数相符不能确定行数、第一行与最后一行的边界、点名朝向、画幅裁切、主点、相位像素排布或曝光时锐度。19 份都是结果码 1，无法检验结果码 0。
- 合成例能遍历 299 和 231 个点位，此处实拍只覆盖各自索引的一部分。处理软件应优先使用可靠的机身表和适用条件，把点群检查用作排查错表的提示。
- 另用 [Exiv2 0.28.9](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9)、[父提交](https://github.com/Exiv2/exiv2/commit/6c0f61e1289bbb7688379ed60f052459206638f8)、[PR #9547 指定提交](https://github.com/Exiv2/exiv2/commit/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c)和外部读取程序逐个重读。各自还原的 613 个点名与 ExifTool 13.68 按文件逐项一致，OP-029 则一致读为矩形。两份本机构建未启用 XMP，每份原图有两条对应警告，发行版没有。点名由外部程序按表生成，不能当成三个软件各自独立发现了标签含义。

## 哪些软件会走位图分支

- [Focus Points v3.6](https://github.com/FocusPointsLrC/Focus-Points/blob/a20882effe0e6ac994fe5a2170703b1f44a137da/focuspoints.lrplugin/NikonDelegates.lua#L105-L141)和[Sift v0.15.2](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/crates/sift-core/src/af/nikon.rs#L209-L231)均有两种记录的处理路径。[digiKam 9.2.0 的 Nikon 提取器](https://invent.kde.org/graphics/digikam/-/blob/v9.2.0/core/libs/metadataengine/focuspoint/focuspoints_extractor_nikon.cpp#L94-196)的点阵名单没有 Z50II，OP-029 则可走直接坐标。此处只核过三者的源码。
- [NFView 另做了函数级复测](../NFView-size/README.md)。OP-058 的首个置位 54，对应 C13。若故意用 23 列会读成 C9。这张按两种列数得出的两套 42 个点名没有交集。没有观察到上述应用实际把这台相机误当成 Z5II。
- 即便点名相同，画面位置也有差异。在未旋转、未裁切的 5568 × 3712 画布上，按各表计算 C13，得到 [Focus Points](https://github.com/FocusPointsLrC/Focus-Points/blob/a20882effe0e6ac994fe5a2170703b1f44a137da/focuspoints.lrplugin/focus_points/nikon/nikon%20z50_2.txt) 的 (3298, 995)、[NFView 开发版](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L12-L22)的 (3304, 998)、[Sift](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/crates/sift-core/src/af/nikon.rs#L7-L10) 的 (3304, 986)。跨六份位图的 244 个点次，后两套公式中心相差中位数 8 像素，最大 20 像素。

## 复算

[逐列数值](scores.csv) · [合计](summary.json) · [标准库程序](columns.py)。使用 Python 3.11 以上，在本目录运行。输出目录和重建的网页请用新名字。打开现成网页无需安装软件。图形代码另用 Chrome 1360、390、320 像素宽度核对 551 组数值，检查切换、反例和显示宽度。

```powershell
python -B ./columns.py --out ./run1
python -B ./build.py ./rebuilt.html
```

手头已有授权原片时可选[整图检查](check_originals.py)。用完整研究包里的 night-lab、并列的 Exiv2-9547 工具、ExifTool 13.68 及一份受测 Exiv2。只在明确指定目录的第一层按大小和 SHA-256 配对，不下载、不写回、不凭文件名猜测。

```powershell
python -B ./check_originals.py --lab ../../night-lab --exiftool C:/tools/exiftool.exe --exiv2 C:/tools/exiv2.exe --inputs D:/sources
```

样张公开可读不等于许可重新发布。对外优先分享算法和合成例。原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。
