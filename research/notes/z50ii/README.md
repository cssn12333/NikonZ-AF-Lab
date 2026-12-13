# Z50II 实拍补查与离线核对

[研究记录索引](../README.md) · [输入清单](manifest.csv) · [位图列数实验](../../../补充研究/Bitmap-columns/README.md) · [软件支持核查](../upstream/z50apps.md)

**同一机型、同一 0402 版本、同一 AF 区域模式 197，既有位图也有直接矩形。** 七份完整 JPEG 中，六份位图共 244 个置位，另一份的位图为空，另有有效矩形。只看机型和区域模式无法断定哪一组字段有效。它们都记录了 `FocusResult = 1`，不能据此判断成片是否清晰。

## 取样与分母

2026-12-13 核查 [Fotopolis 样片页](https://www.fotopolis.pl/testy/aparaty/38229-nikon-z50-ii-pierwsze-wrazenia-i-zdjecia-przykladowe-raw)、Optyczne 的 [2024 发布会图库](https://www.optyczne.pl/20552-news-Nikon_Z50_II_-_zdj%C4%99cia_przyk%C5%82adowe.html)和 [2025 评测页](https://www.optyczne.pl/509.10-Test_aparatu-Nikon_Z50_II_Zdj%C4%99cia_przyk%C5%82adowe.html)。后两页有 36 个相同样片链接。按文件计数，MPO 中的从属缩略图不重复计。其他三处各有一次请求被拒，未继续取样，均不计入分母。

|来源|区域模式码|记录方式|有效前缀数|置位总数|其中完整核对|
|---|---:|---|---:|---:|---:|
|Fotopolis|193|矩形|5|0|0|
|Fotopolis|197|矩形|1|0|0|
|Optyczne|195|矩形|3|0|0|
|Optyczne|197|位图|9|382|6|
|Optyczne|197|矩形|6|0|1|

24 个前缀均为开头 65,538 字节，包含完整的首个 EXIF APP1。7 份完整样片来自其中 7 个前缀，主图均为 5568 × 3712。表内矩形行的 0 表示位图没有置位，直接坐标另行读取。以上计数仅描述这批可用输入。

### 七份整件的选择

1. 首批为 OP-073、OP-046，分别有 29、41 个置位。首批有意包含最末一行 K 的样本。
2. 在取得追加整图前，按已看到的头部发现顺序固定 OP-062、OP-050、OP-058、OP-066、OP-070、OP-077、OP-081，从中取前四个合格者。仅排除人像、文件不完整或与前缀不符、重复曝光和不可读样本。前四份全部合格，分别有 34、49、42、49 个置位。部分场景重复，属于同批追加检查，不能称作独立盲测。
3. 另取 OP-029 做直接矩形对照。六份位图恰好均为 AF-S，这份对照为 AF-C。仅有前缀的 OP-054 同样为 AF-S、区域模式 197，却使用直接矩形。不能由六份样本推断所有 AF-S 都写位图。

## 如何复核

[清单](manifest.csv)列出 `id`（本研究编号）、`source`（来源）、`cohort`（`first` 首批、`extra` 追加、`direct` 矩形对照、`prefix` 仅核前缀）、`area`（区域模式码）、`layout`（位图或直接矩形）、`points`（位图置位数）、两列 SHA-256 及来源链接 `url`。`full_sha256` 为空时，仅能确认前缀，不能认证整件。图片、头部原块和设备标识均未附入。原片使用条件以来源站点为准。

使用 Python 3.10 或更新版本，在本目录运行。第一条只用内存构造的片段和公开清单，不需样片。其余命令用已获准使用的文件，`samples` 代表自行准备的目录。脚本不访问网络，不改写样片，也不需要按本地编号重命名。文件名相同与否不影响判定。

~~~powershell
python -B test_verify.py -v
python -B verify.py samples
python -B verify.py --scope full samples
python -B verify.py --scope all samples
~~~

- 默认检查任意非空子集。可直接传入一个或多个文件，或一个仅含相应样片的文件夹。文件夹只读顶层 `.jpg`、`.jpeg`，对未知文件或摘要不符会报错。
- `full` 要求 7 份完整文件均与清单相符。`all` 额外要求见到全部 24 个不同前缀。完整 JPEG 已包含自身前缀，若同一文件的前缀和原件同时在场，只计一次。原始七份整件单独运行应得 7 个不同前缀、7 个完整核对、244 个置位。
- 可加 `--exiftool` 指定可信的 [ExifTool 13.68](https://github.com/exiftool/exiftool/tree/13.68) 可执行文件。若用 Perl 发行包，再加 `--perl`。核对器向 ExifTool 传入 APP1 内的完整 TIFF，不把截断 JPEG 当作整张照片读入。

~~~powershell
python -B verify.py --scope all --exiftool ./Image-ExifTool-13.68/exiftool --perl samples
~~~

### 核对方法与边界

[核对器](verify.py)先匹配前缀摘要，再经 Exif IFD、Nikon MakerNote 内部 TIFF 找到 `0x00B7`。只处理这批文件的首段 APP1 结构。80 字节的 `0402` 记录按零基偏移读取。偏移 4 是检测码、5 是区域模式码、7 是坐标标志、74 是结果码。从偏移 10 开始低位优先检查 231 个有效位，填充位应为 0。按 21 列计算 A1 至 K21。偏移 62 起另取六个小端 16 位数，依次为画布宽高、矩形中心及框宽高。可选对照会检查 ExifTool 的机型、版本、标签值、点名和矩形，参见[模式判断](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4943-L4990)和[机型点名](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1635-L1669)。

原核查还对七张整图解码主图，对照完整文件与前缀内的 AF 记录。发布版脚本通过已知文件摘要核对身份，独立解析前缀，不重新渲染照片。记录方向按文件保存顺序解释。这里没有机内回放或逐点光学真值，不能推断眼睛位置、物理测距像素布局或对焦命中率。
