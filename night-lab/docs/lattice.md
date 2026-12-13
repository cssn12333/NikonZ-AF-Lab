# Z5II 单点对焦坐标的格距与编号

**在 63 张 FX、AF-S、Single 照片中，直接记录的 18 个不同位置都精确满足 x = 3023 + 261i、y = 2016 + 284j。** 原点取最靠近画面中心的记录，i 向右、j 向下。步长单位为机身记录的 6048 × 4032 坐标像素。只有部分位置实际出现，不能据此确认所有边缘点，或直接给自动区域的位图指定坐标。

![实测单点坐标与样本数](../examples/lattice/lattice.svg)

[摘要](../examples/lattice/summary.json) · [按位置汇总](../examples/lattice/positions.csv) · [模式分组](../examples/lattice/groups.csv) · [对照组](../examples/lattice/controls.csv) · [自动区域](../examples/lattice/auto.csv) · [条件性比较](../examples/lattice/transfer.csv)

## 从文件头到单点样本

来源是 [Optyczne 的 Z5II 评测样片页](https://www.optyczne.pl/513.10-Test_aparatu-Nikon_Z5_II.html)和 [dkamera 的 Z5II 样片页](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html)。本次只处理预先截取的 256 KiB JPEG 头部或 288 KiB NEF 头部。未解码图像、未检查整文件完整性，也未将第三方媒体图片、头部、序列号、拍摄时刻或快门计数写入示例。

- Optyczne 的 OP-01 至 OP-66 为 66 个 JPEG 头。dkamera 的 DK-01 至 DK-18 为 18 个单独的 JPEG 头，DKP-01 至 DKP-06 为另 6 个配对 JPEG 头。
- dkamera 的 6 个 DK-xx.nef 对应 DKP-xx.jpg。逐对核对快门计数、80 字节 AFInfo2、裁切和对焦模式，一致后只保留 JPEG。直接按 DK 同名配对会把不同照片配在一起。96 份头部去掉这 6 个重复载体后剩 90 份，不能保证每张都代表独立场景。
- 独立沿 JPEG APP1 / TIFF、ExifIFD、Nikon Type 3 MakerNote 找到 0x00B7，复核版本 0402。以零基偏移读取测量方式 4、区域 5、坐标标志 7、几何字段 62–73，每项对照 [ExifTool 13.68 的解码](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4923-L5065)。机型均为 NIKON Z5_2，机身固件记录 01.00.d1，方向 1，画幅 FX。
- 86 份有直接坐标，包括 AF-S 单点 63、AF-S 宽区域小 7、手动单点 13、AF-C 宽区域大 3。另有 4 份 AF-S 自动区域，仅记录点阵。AF-S 是对焦模式，Single、Wide、Auto 是区域选项。两者分开筛选。

## 如何得到 261 和 284

先只用 OP 的 40 张 AF-S 单点图，覆盖 17 个不同位置。取各轴观测中最靠近 (3024,2016) 的值作参考，得到 (3023,2016)。分轴对所有相对位移取最大公约数，结果为 261、284。示例 OP-01 的 (2762,2016) 向左一格，OP-03 的 (2501,2016) 向左两格。纵向既有 1732、2016、2300，也有 1164 和 2584。全部单点框为 293 × 316。

然后固定原点和步长，检查 dkamera 的 23 张 AF-S 单点照片，23 张均为整数格距。它们只含 3 个不同位置，其中有 1 个在 OP 中未出现，即 (3284,2016)。这属于跨来源的事后复核。分析前已看过两站的记录，未做前瞻盲测。

格距在这里指**能解释现有坐标的最大整数步长**。如果拍摄时只用隔点选择，实际可选步长可能更小。坐标只覆盖 i = −4 至 +4 内的 7 列和 j = −3 至 +2 的 6 行。样本没有覆盖左、右和上下边缘，也未证明 x 比几何中心小 1 像素的原因。

### 两个独立的尺寸检查和一个反例

| 对照组 | 观测 | 可以检验的关系 |
|---|---|---|
| AF-S 宽区域小，7 张 | 6 个位置，框为 815 × 884 | 相对单点宽度多 522 = 2 × 261，高度多 568 = 2 × 284。各位置的 x 相对单点格线多 1，y 完全落在格线上。 |
| 手动单点，13 张 | 只出现 (3284,2868)，框为 293 × 316 | 沿用单点原点得到 (+1,+3)。只能补充一个位置，不能计为 AF-S。 |
| AF-C 宽区域大，3 张 | 框大小各不相同 | 三张均偏离单点格线，横纵向各自的最大绝对残差为 120 和 124 像素。不能把所有直接坐标强行取整到单点格线。 |

宽区域小与单点还有一个共同的数值关系。单点各轴框长等于一步加 32 像素，宽区域小等于三步加 32 像素。该关系描述元数据里的框尺寸，无法推断相位窗的真实大小。

另按 AFInfo2 偏移 4 分类，63 张单点照片中 28 张为码 1，35 张为码 2。[ExifTool 的命名](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L929-L933)分别为 Contrast Detect、Hybrid。3 个相同坐标在不同照片中出现过两种码，例 OP-51 与 OP-52 均为 (3023,1164)。单个字段没有时间顺序，无法证明一次对焦中反差检测与相位检测的先后、次数或触发条件。

## 能否从单点倒推出自动区域编号

[尼康 FX 规格](https://onlinemanual.nikonimglib.com/z5II/en/specifications_379.html)分别给出单点 273、自动区域 299。86 份直接坐标记录中，偏移 8、76 的两个小端 16 位数与 38 字节位图全部为零。因此这里没有读出单点的实机顺序编号。

- 若假设单点排成 21 列 × 13 行且从左上逐行零基排列，候选编号为 136 + i + 21j。ExifTool 的两个方位数字与 (11+i, 7+j) 在这 63 张上全部一致。[其代码](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5014-L5041)用 260、286 作估计除数后取整数，方位分箱相同并不表示物理步长就是这两个除数。
- 若再假设两种模式的中心及相对格号共享，23 × 13 自动区域的候选位号就变成 149 + i + 23j，中心标记 G12。OP-01 的单点相对格号 (−1,0) 因此会被试配到 G11。这条对应关系仍待实机核验。
- 按上面这一假设，把 18 个不同位置各计一次，与[公开公式](../../af-lab/docs/z5-metadata.md)在相同相对格号的中心比较。欧氏距离中位数为 Focus Points 完整输入 9.42 像素、NFView 3.30 像素、digiKam 309.82 像素。只能描述与这条假设的相容性。没有同一张照片同时给出两套真值，不能据此判定自动区域的映射优劣。表中 `extrapolated` 另列将公式延伸到 273 个格点的结果，未计入实测。

### 相同的位图可以有不同附加数值

四份 AF-S 自动区域记录的两个附加数值各自相等，若当作零基位号也各自命中位图。OP-39 和 OP-40 都覆盖 E10–K16 的相同 7 × 7 方阵，偏移 8 与 76 在前者均为 148，在后者均为 173。中央格是 173。相同位图给出不同数值，足以排除“该数值只由位图决定”以及“始终是位图几何中心”的解释。另一个公开样本 7742 的数值 149 甚至没有命中该片位图，详见[前期对照](../../af-lab/docs/z5-metadata.md)。暂不能称之为主对焦点。

后续可在固定机位、固定画幅下逐次移动单点，记录每次真实按键步数，覆盖四边和中心。另用自动区域拍摄可区分位置的目标并保留机内回放。只有单独验证了相对格号的跨模式对应，才能把这里的整数公式用到多点映射上。

## 离线复现

并列放置 `af-lab` 和 `night-lab`，在后者下运行。需要 Python 3.13、NumPy、Pillow 与 ExifTool 13.68。样本身份见[公开前缀清单](../examples/gallery/headers.csv)中 OP、DK、DKP 三组的 96 行。复核时按每行的 `bytes` 读取前缀，核对 `prefix_sha256`。如果备齐清单全部 154 份，也可先运行[图库核验](gallery.md)完成散列检查。

格距脚本本身只按 96 个固定文件名读取，检查机型、结构、配对和解码，不读取私有链接清单，也不核对前缀散列。缺文件、模式结构变化、配对或解码不一致时停止。命令会更新输出目录中的同名统计文件。

```powershell
python -m afnight.lattice --source-dir ../private/night/gallery/long --out ../private/night/lattice/results
python -m unittest discover -s tests -p test_lattice.py -v
```
