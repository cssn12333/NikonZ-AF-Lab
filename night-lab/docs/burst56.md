# 为什么一趟连拍的帧号会整组消失

**ExifTool 13.68 解析部分 Nikon Z5II 连拍时会漏掉五个字段。** 已在三份 Z5II 完整文件（两次拍摄）、两份其他机型的 CC0 完整原片、合成边界测试、源码和单行改动的对照实验中复现。它会影响按趟分组和顺序核查，不能解释机身为何失焦。

[英文问题草稿](../examples/burst56/report.md) · [一行候选补丁](../examples/burst56/presence.patch) · [独立生成器](../afnight/burst56.py) · [273 例汇总](../examples/burst56/summary.json) · [跨图库复核](gallery.md)

## 先从两张实拍说起

[dkamera 公开样张页](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html)有两张序号同为 04 的 JPEG。第一张来自普通 JPEG 区，第二张来自 RAW 配对区，后者才与 RAW 04 同拍。只看文件名合并会出错。

| 输入 | 0x0056 偏移 4 的四个字节，小端 | 独立拆得起始文件号 | 趟内帧号 | 原版 ExifTool | 单行实验副本 |
|---|---|---:|---:|---|---|
| [DK-04 普通 JPEG](https://www.dkamera.de/media/testberichte/nikon/z5ii/6_beispielaufnahmen/bilder/1_jpg/04.jpg) | 00 22 20 03 | 272 | 1 | 五项空 | 272、1 |
| [DKP-04 配对 JPEG](https://www.dkamera.de/media/testberichte/nikon/z5ii/6_beispielaufnahmen/bilder/3_raw_jpg/jpg/04.jpg) | 00 4d 20 03 | 616 | 5 | 五项空 | 616、5 |
| [DK-04 NEF](https://www.dkamera.de/media/testberichte/nikon/z5ii/6_beispielaufnahmen/bilder/4_real_raw/04.NEF?download) | 00 4d 20 03 | 616 | 5 | 五项空 | 616、5 |

三份文件都另取了完整原件检查。原版和试验副本读取这三份完整文件时均无 Warning 或 Error。NEF 也可能记录以 JPEG 开始的序列，因此按扩展名决定是否修正会出错。三个样本的第一个字节都为 0，其余三个字节有效。

## 独立来源的补充验证

在 [raw.pixls.us](https://raw.pixls.us/) 取得两份 CC0 公开完整 NEF。逐份对照归档清单的 SHA-256。两份都记录起始类型代码 0，ExifTool 将该代码解释为 JPG。不能由此判断照片实际存储格式，以下文件本身均为 NEF。

| 清单样本 | 固件字段 | 原版五项 | 试验副本，卡槽 / 目录 / 起始号 / 类型 / 帧号 |
|---|---|---|---|
| [5147 · Z9](https://raw.pixls.us/getfile.php/5147/nice/Nikon%20-%20Z%209%20-%208bit%208bit%20compressed%20%283%3A2%29.NEF) | 01.00.k0 | 全空 | 1 / 100 / 16 / JPG / 3 |
| [6885 · Zf](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF) | 01.00.h0 | 全空 | 1 / 100 / 40 / JPG / 1 |

5147 在两个版本均有另一个 AutoCaptureOffset 短数据提示。6885 两版本均无警告，可优先用它复现。两份是专门按低字节筛出的反例，不能并入发生频率分母。文件哈希和报告见[上游复核草稿](../examples/burst56/report.md)。

## 发生在哪一步

[上游 Nikon.pm 固定版本](https://github.com/exiftool/exiftool/blob/3d7a0538324e9b04aa8930201b007009491321d2/lib/Image/ExifTool/Nikon.pm#L12299-L12361)与本次 13.68 的 Nikon.pm 文件哈希相同。代码先读取 BurstFlag，再用它决定是否展示起始卡槽、文件夹、图像号、图像类型和帧号。标记从偏移 4 读取，未指定格式。[二进制解析器](https://github.com/exiftool/exiftool/blob/3d7a0538324e9b04aa8930201b007009491321d2/lib/Image/ExifTool.pm#L9939-L9959)在此默认取单字节，而实际起始信息跨四字节。

对本批小端 0100 布局，设 S 为卡槽号，D 为文件夹号，I 为起始文件号，T 为起始图像类型。按上游位掩码重新组合得

~~~text
W = ((S - 1) << 29) | (D << 19) | (I << 5) | T
byte[4] = 32 × (I mod 8) + T
~~~

当 T 为 JPEG 对应的 0、I 被 8 整除，低字节必为 0。用整个 W 判定时，合法的起始文件夹和编号仍在。以 NEF 为起始类型时 T=2，完全相同的编号不会让低字节归零。I 是整趟的起始号，同一趟内各张若都保存相同的起始信息，整组就会一起缺字段。不能据此推断真实照片中恰有八分之一的趟次受影响。

## 怎样复现

在 night-lab 根目录打开 PowerShell。Python 脚本只需 Pillow 和本机 ExifTool。生成的 JPEG 只有 16×16 个灰色像素，不包含任何摄影者的文件。`--keep` 保留人工样本。代码不改写 ExifTool。已有输出目录会被拒绝。

~~~powershell
python -B -m afnight.burst56 --out ../private/night/repro-original --exiftool ../private/tools/Image-ExifTool-13.68/exiftool --keep
python -B -m unittest discover -s tests -p test_burst56.py -v
~~~

在与原安装隔离的源码副本里，只给 `%Image::ExifTool::Nikon::MakerNotes0x56` 中 `Name => 'BurstFlag'` 添加一项 `Format => 'int32u',`。其余解码逻辑、条件、比例和标签不变。候选补丁已在原版副本上做正向检查，在试验副本上做逆向检查，均可干净匹配。使用本机另存的试验副本对照时运行

~~~powershell
python -B -m afnight.burst56 --out ../private/night/repro-compare --exiftool ../private/tools/Image-ExifTool-13.68/exiftool --compare ../private/night/gallery/exiftool-local/exiftool
~~~

| 合成条件 | 案例 | 原版漏显示 | 实验副本漏显示 |
|---|---:|---:|---:|
| JPEG 起始，编号为 8 的倍数 | 22 | 22 | 0 |
| JPEG 起始，其他编号 | 114 | 0 | 0 |
| NEF 起始，同样的全部编号 | 136 | 0 | 0 |
| 起始和帧号均为零 | 1 | 0，正确留空 | 0，正确留空 |

选取 1–64、272、616、9992、9999，分别测试两个卡槽和两种起始类型，再加空记录。每项核对全部五个字段。单元测试另对 1–9999 与两种类型做编码往返和低字节恒等式检验。后者没有调用 19,998 次 ExifTool，不计入 273 例。

## 独立 Perl 回归与发布版对照

给上游复现优先用 [burst56.t](../examples/burst56/burst56.t)。它不依赖 Python、Pillow 或相机原图。在 ExifTool 源码根目录运行 `perl -Ilib 路径/burst56.t`。通过 [ImageInfo 的内存读取方式](https://metacpan.org/pod/Image::ExifTool#ImageInfo)构造九个最小 TIFF 头。用手写的固定四字节值独立于 Python 生成器，复用同一个解析对象，开头和结尾放不同尾标记的空记录。每项检查能否正常读取、整组标签数值是否符合预期。

- [13.50](https://github.com/exiftool/exiftool/blob/13.50/lib/Image/ExifTool/Nikon.pm) 源码没有该起始编号字段。[13.51](https://github.com/exiftool/exiftool/blob/13.51/lib/Image/ExifTool/Nikon.pm) 已有该字段和未声明宽度的 BurstFlag。这里比较的是源码。
- 实际跑了四个 [CPAN 版本及哈希](../examples/burst56/versions.json)。13.55、13.65、13.66、13.68 原版各失败 4/18 项，均为第 6、12、14、16 项。四个版本各只改这一行后，分别通过全部 18 项。
- 再独立取两份干净的 [13.68 发行包](https://cpan.metacpan.org/authors/id/E/EX/EXIFTOOL/Image-ExifTool-13.68.tar.gz) 解压副本，在各自源码根目录运行 `prove -Ilib t`。原版和单行试验版各通过发行包自带的 116 个文件、612 个测试，包括 Nikon.t。新增的 18 项另算。现有套件没有充分覆盖所有写入和异常布局。

## 范围和下一步

- 在 [154 份 Z5II 文件头](gallery.md)中，121 份起始字段确实为空，30 份原版读对，3 份原版漏报。改动后 154 份均与独立拆解一致，同时核对了所选非连拍字段。本次未覆盖所有尼康机型、未知布局、损坏 MakerNote、该字段的完整写回路径和其余版本。上游可能更希望以独立的帧号或其他条件作为存在性判据，建议先补回归用例。
- 发现 `PixelShiftActive` 的语义还需单独核对。扩大读取宽度无法验证另一处标志的含义，也不该一并改名。
- 对 AF 研究最直接的影响是不能把缺少 `BurstShotNumber` 直接当成单拍。在未确认的版本中，可记录相邻快门数、时间、原始连拍片段和明示分组，多项证据冲突时保留缺失。
- 原版 Nikon.pm 的 SHA-256 为 `1f3c4fcfb4898e331a113bb8a6b320c93e727a6b9572cdb6a367e648c7eb28ce`。本机试验副本为 `a14b82ada5fbdd3a8aebf1dc3fb51a1645ec86d6a843379f8f70ca999cc080de`。未修改原安装，未发帖或提交补丁。
