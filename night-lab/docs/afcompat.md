# 同样的 0402，为什么一台读 A23，另一台读 B2？

**只看 0402 版本号不足以确定点阵形状。** 把一段完全相同的 80 字节对焦信息放进两张空白 JPEG，只换机身名称，ExifTool 13.68 分别读出 A23 和 B2。两台机身都可写入 0402，这一点另有 26 份完整实拍文件验证。下面把真实文件、合成反例和解析建议分开。

[实拍数值](../examples/afcompat/real.csv)　·　[文件来源与整文件散列](../examples/afcompat/sources.csv)　·　[合成数值](../examples/afcompat/synthetic.csv)　·　[英文需求草稿](../examples/afcompat/request.md)　·　[独立复现程序](../afnight/afcompat.py)

## 两套工具各自读到了什么

对同一个文件运行 [Exiv2 v0.28.9 Windows AMD64](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9) 与 [ExifTool 13.68](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4923-L5070)。再按文件目录、Nikon MakerNote 与 0x00b7 偏移独立读数。26 份 0402 的 Exiv2 整块输出均与原字节完全相同，ExifTool 的点名或矩形、区域模式、检测方式、坐标可用性和结果值都与按字段复算相符。

|实拍文件|数量|Exiv2 读取|ExifTool 与独立复算|
|---|---:|---|---|
|Z5II，位图|13|80 个字节，未拆分|11 份 CC0 加两份 PB，按 13 行、23 列逐位置核对|
|Z5II，坐标|4|同上|单点 3 份，宽区域 S 1 份，均有完整画布和矩形|
|Z50II，坐标|9|同上|3D 跟踪，均为 5568 × 3712 的记录画布|
|D750，0100 阳性对照|1|13 个具名子字段|核型号和版本，旧字段语义不参与比较|

这里按文件数检验解析程序。一张 JPEG 和一张 NEF 可以来自同一曝光。[DK-04 的两个 JPEG](burst56.md)中只有 DKP-04 与 DK-04.nef 配对。已在其他章节用过的原片不能再计作独立拍摄。Z50II 的 9 份文件来自 [raw.pixls.us](https://raw.pixls.us/) 7762–7770，含 3:2、1:1、16:9 各三种压缩，照片的最终画幅与 0402 内记录的坐标画布应分别处理。所有 0402 原件的结果均为 1，没有提供真实反例去验证 0 的含义。

[Exiv2 当前受测版本的选择表](https://github.com/Exiv2/exiv2/blob/v0.28.9/src/makernote_int.cpp#L912-L913)列出旧版 0100 和 0101，[两种旧布局](https://github.com/Exiv2/exiv2/blob/v0.28.9/src/tiffimage_int.cpp#L342-L400)将偏移 7 解释为主点。0402 在这里表示坐标是否可用。直接套旧表会把 0 或 1 当点号。已有[上游讨论 #646](https://github.com/Exiv2/exiv2/issues/646)涉及 D850，不能据此认定 0402 也已经支持。此次只核验指定版本的命令行输出，没有测试各软件的额外解码、界面回放和写回。

## 可以提交的最小反例

在自动区域或 3D 跟踪的点阵条件下，从第 10 字节起按低位优先数。所有偏移和位索引从 0 起算。两张合成图都令第 12 字节为 64，也就是置位索引 22，模式 207，坐标标记 0。两张都没有指定主点。

|型号|[点名表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1635-L1669)|索引 22 的行列|读到的名称|
|---|---|---|---|
|NIKON Z5_2|299 位，13 × 23|行 0，列 22|A23|
|NIKON Z50_2|231 位，11 × 21|行 1，列 1|B2|

**这是合成输入对软件行为的检验。** 本轮 Z50II 原片都走坐标分支，仍需实拍位图检验点阵命名。空白 JPEG 上的矩形只是字段载体，不代表那台相机会产生这些数值组合。未使用未知字节猜测主点，也不判断照片是否合焦。

全部 545 项包括 530 个单位置位、上述同块双机、两台各三档区域模式乘两档结果的 12 项坐标对照，以及 1 个 D750 旧版对照。12 项将同一矩形与结果 0、1 分开编码，防止下游见到坐标就记作成功。受测工具的输出与预先设定的两种读取路径一致。Exiv2 保留原字节使下游仍可自行读取。

## 本地重跑

在 night-lab 下用已安装 Pillow 的 Python 运行。按实际位置填写两套程序路径。ExifTool 采用 Perl 脚本时还须有 Perl。Exiv2 受测压缩包的 SHA-256 为 `47b455d7102d5d3b92227e580c582d4c36f0291902dc70af95062c32852d3f1c`。

~~~powershell
python -B -m afnight.afcompat --exiv2 C:\tools\exiv2.exe --exiftool C:\tools\exiftool.exe --out ../private/check-0402 --save-fixtures
~~~

若要复核完整原片，按上方清单准备 27 个同名、同散列文件，可分多个目录。再运行一次，指定新输出目录，并加 `--manifest examples/afcompat/sources.csv --inputs ../private/full0402`。可以给 `--inputs` 多个目录。程序不联网，只匹配清单里的文件名，完整性检查通过才读取。若所用版本已增加子字段，程序会因与基线不同而停止，需要先核对新版行为。测试当前只支持这批文件的容器结构、模式和字段组合。
