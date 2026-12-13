# 把 Exiv2 的 0402 读取结果接回现有工具

**给维护者的建议变了。** [Exiv2 #9547](https://github.com/Exiv2/exiv2/pull/9547) 已实现坐标和状态分组，2026-12-13 查询时仍为开放的合并请求。原先 0.28.9 报告里的现象可以复现，向上游反馈时改用[补充测试草稿](PR-review.md)。没有向任何项目投稿。

**后续独立取样。** 在本节固定的 26 份文件以外，又找到六份 Z50II 位图和一份相同区域模式的矩形，三套读取路径逐份核验一致。新增的 244 个点名也与 ExifTool 对齐。详见[点阵结构核查](../Bitmap-columns/README.md)，两次结果各自保留。

## 最有用的一点

在本次构建中，旧版给出完整的 80 字节，新分支能直接读出坐标等字段。再开 [`-u`](https://exiv2.org/manpage.html) 显示未知字段，可以读到 `Exif.NikonAf24.0x0008` 保留的 54 字节。它覆盖原块偏移 8 至 61。对本组位图从原块偏移 10 开始读，即跳过这 54 字节的前两字节。必须同时看机身型号、坐标可用标志、版本和长度。尚不能假定匿名字段名在下个版本仍然可用。

[小型读取程序](autofocus.py)能把两个版本的结果转成相同的 JSON。给出有记录依据的矩形，或者按 [ExifTool 13.68 的两张点阵表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1635-L1669)推算的点名。后者由程序自己计算。相同的第 22 位，在 Z5II 读 A23，在 Z50II 读 B2。单凭点名不能推断主点、绿框、真实焦面或照片锐度。

在含本说明的文件夹打开 PowerShell，替换 Exiv2 和待测文件路径。下例只读，输出不含照片、序列号和拍摄位置。请只处理可信来源。提供的代码需要 Python 3.11 或更高，未附带 Exiv2 程序。

```powershell
python -B ./autofocus.py C:/tools/exiv2.exe D:/photos/example.NEF
```

限 NIKON Z5_2 和 NIKON Z50_2，限当前测试的 0402、80 字节和字段组合。未知条件会报错，不能把报错算作未合焦。仅给出记录画布中的中心与宽高，未旋转、去畸变或换算为最终输出像素。标志 0 时即使六个数全是零，也没有有效矩形。参看 [PR 字段说明](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/doc/nikon-afinfo2.md)、[字段布局与保留区](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/src/tiffimage_int.cpp#L439-L469) 和 [ExifTool 的对应实现](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4923-L5070)。

## 在同一批输入上比较

|输入|规模|实际检查|
|---|---:|---|
|Z5II 公开文件|13 位图，4 矩形|13 份共 369 个点名，按文件保留重复，与冻结的 ExifTool 表逐项一致|
|Z50II 公开文件|9 矩形|矩形和画布均一致。这份固定清单没有 Z50II 位图|
|D750 旧版 0100|1 实拍，1 合成|两个版本的 AF 标签输出一致。专用于两台 Z 的小工具拒绝此型号|
|自行生成的空白 JPEG|532 位图，12 矩形|单位置位 530 例、同块跨机身两例、两机身各三种模式和两种结果的矩形。544 个 80 字节块在改写 Artist 后均保留|
|独立 EXV 元数据|4 种内容配置 × 4 种字节序|16 例全过，包括 8 个内外字节序相反的样本。与 JPEG 共享测试逻辑，不计作实拍|

每个 0402 块都要求旧版给出的字节等于原始块，再用新分支的版本、十个数值和三处未命名字节重建整块。26 份真实输入共 2,080 字节，544 份合成 JPEG 共 43,520 字节，逐字节相同。真实输入中另有 182 个非空数值逐项与冻结表相符。其余 78 个是 13 份位图的六个零，ExifTool 在这批位图上不输出对应几何值。不能把空值说成数值零。26 份含同次拍摄的一对 JPEG 与 RAW，所有 0402 实拍输入的结果码都是 1，0 只来自合成。

- [父提交与新分支](paired.json)和[发行版与新分支](release.json)分别记录程序散列和计数。两个比较各生成 572 行数据，`audit.csv` 的 SHA-256 均为 `8dd4eaab8aa514cdf01ac833fe858d0ea74f19e4c3261a4b7694c6d7ac826b16`。`release.json` 的 `parent_sha256` 指这轮对照侧的官方 0.28.9 可执行文件。
- 单独检查单文件读取路径。三个版本各读 16 个 EXV、26 个 0402 文件，均与相应参考相符，三次均拒绝 D750。命令行的两个自编译版本在 27 份完整文件上各报告 54 条 XMP 警告，原因是构建没有启用 XMP。官方 0.28.9 无这两类警告。不能据此评价 XMP 支持。
- 另用本机可执行文件路径替代上游测试框架入口，运行[上游原测试](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/tests/bugfixes/github/test_nikon_afinfo2.py)中几何与字节序、相位区域模式、写回保留三项，全过。未运行上游完整测试套件。没有改动任何实拍输入。

## 复现

两份源码分别取自[父提交 6c0f61e1](https://github.com/Exiv2/exiv2/commit/6c0f61e1289bbb7688379ed60f052459206638f8)和[分支 51d04e3a](https://github.com/Exiv2/exiv2/commit/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c)。本机按提交文件树核验所用新源码，再从父提交取六份修改过的 C++ 源文件，逐段应用官方差异并核对产物散列。以相同选项各构建一次。二者命令行版本显示都为 1.00.0.9，需用提交号区分。额外对照为 [Windows x64 0.28.9](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9)。

本机为 Windows、MinGW GCC 13.2、CMake 3.29、C++20、Python 3.13.7。用 `MinGW Makefiles`、`Release`、`-O0 -DNDEBUG`，关掉共享库、INIH、PNG、XMP、BMFF、Brotli、WebReady、NLS、Video、示例和 LensData，启用 exiv2 命令行。运行时确保相应编译器的动态链接库可用。不同构建不要求可执行文件散列相同。

**不用照片的最小复查**只需[review.py](review.py)和两份 Exiv2。把旧版放前面。程序会在当前目录生成临时 EXV 并于结束时清理。

```powershell
python -B ./review.py C:/tools/parent/exiv2.exe C:/tools/pr/exiv2.exe
```

**重算整组**还需要 AF Lab v0.2.0 的 night-lab 目录和 Pillow。[compare.py](compare.py)默认只生成并读取空白 JPEG。加 `--rewrite-synthetic` 才向本轮自行生成的 544 张空白图写入 512 字符的 Artist。可选的 `--inputs` 后列出完整文件所在目录，按该版 `night-lab/examples/afcompat/sources.csv` 的名字、大小和 SHA-256 校验 27 份文件，读前读后各查一次。所有输入均由使用者按自身权限提供。脚本不联网。输出目录必须还不存在。

```powershell
python -B ./compare.py C:/tools/parent/exiv2.exe C:/tools/pr/exiv2.exe ../../night-lab ./run-synth --rewrite-synthetic
python -B ./compare.py C:/tools/parent/exiv2.exe C:/tools/pr/exiv2.exe ../../night-lab ./run-all --rewrite-synthetic --inputs D:/sources
```

本补充只含原创检查代码、说明和汇总。未分发照片、上游源码和二进制。原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。
