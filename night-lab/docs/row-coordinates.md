# 从 Z6 的第 32 行到 Z5II 的蓝色采样行

**RawTherapee 的 Z6 参数以第 32 行为修正中心。三张 Z5II 无损 NEF 的蓝位残差低谷落在第 33 行所属的那一组。** 两组只差一行，但软件也对另一边的第 31 行给了相同权重。比较这两边的蓝位，33 行那组的水平残差约低 27%。这个差异值得单独复核。它不足以给 Z5II 填入 32、33 或其他相位偏移。

[行残差](rows.md) · [独立频谱](spectral.md) · [按余数枚举](../examples/rows/coords.csv) · [英文核查草稿，未发送](../examples/rows/upstream.md)

## 先把行号对齐

本文的“相位”指行号除以 12 的余数。这里没有提取相机用于测距的左右瞳图像，也没有测量两幅图像的相位差。行列均从 0 起，在旋转和去马赛克之前读数组。坐标写成 (x,y)，数组写成 [y,x]。

[实测输入](../examples/rows/files.csv)与[解码检查](../afnight/rows.py)使用完整单通道 RAW 数组。三张文件的色表均为 RGGB，左、上可见区边距均为 0。每个数组元素只有一个采样值，颜色由位置决定。偶数行为 R、G1，奇数行为 G2、B。蓝位取奇行奇列，蓝平面第 k 行对应文件数组第 2k+1 行。每隔 12 条文件行，相当于蓝平面每隔 6 行。

| 零基文件行 y | y 除以 12 的余数 | 列 0、1 的颜色 | 蓝平面行号 | Z6 行噪声混合权重 |
|---:|---:|---|---:|---:|
| 31 | 7 | G2、B | 15 | 1 |
| 32 | 8 | R、G1 | 无 | 1 |
| 33 | 9 | G2、B | 16 | 1 |

上表展示编号和权重。残差计算跳过边缘，比较的是整组行，未单独取第 33 行作证。蓝平面的 k 除以 6 余 4 时，文件行号除以 12 余 9。若只给出“每 6 行”而省略所在平面，就会与整幅 RAW 的单位混淆。

### 换成机内照片坐标会怎样

[ExifTool 的 CropHiSpeed 转换](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1692-L1716)给出名义大画幅和文件窗口起点。[CropArea](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L2177-L2182)另给出文件内的输出矩形。结合[逐张裁切值](../examples/geometry/photos.csv)，令 Y0 为第一步的上偏移，T 为第二步的上偏移。若直接从完整数组读取第 y 行，在名义大画幅中为 Y0+y，在未缩放的输出窗口内为 y−T。此处只检查整数坐标，不模拟畸变校正、减震或显示器变换。

| 样本 | 原始数组宽 × 高 | Y0 | T | 输出宽 × 高 | 大画幅余数 9 对应的输出余数 |
|---|---:|---:|---:|---:|---:|
| 7745，FX | 6064 × 4040 | 0 | 4 | 6048 × 4032 | 5 |
| 7744，1:1 | 4048 × 4040 | 0 | 4 | 4032 × 4032 | 5 |
| 7746，DX | 4000 × 2672 | 684 | 8 | 3984 × 2656 | 1 |

**这三张分不出周期锚定在文件起点还是名义大画幅起点。** 684 恰好是 12 的 57 倍，所以加不加 Y0，余数都相同。去掉 4 或 8 行也不改变 Bayer 的奇偶，却会改变余数。要检验两种起点，需另找 Y0 不能被 12 整除且解码方式可比的原片。还需单独确认相机在该模式下是否沿用相同的采样方式。

[本次解码版本](../examples/rows/result.json)中，rawpy 0.28.0 的 [raw_image_visible](https://github.com/letmaik/rawpy/blob/2705f5b223c162c3cbc48474fe1a01c3cf09fa4f/rawpy/_rawpy.pyx#L623-L632)按可见区边距取切片，[raw_color](https://github.com/letmaik/rawpy/blob/2705f5b223c162c3cbc48474fe1a01c3cf09fa4f/rawpy/_rawpy.pyx#L699-L710)接受完整数组的坐标。另列的 [crop_top_margin](https://github.com/letmaik/rawpy/blob/2705f5b223c162c3cbc48474fe1a01c3cf09fa4f/rawpy/_rawpy.pyx#L659-L679)来自厂商内裁，丢失时偏移也可能显示为 0。LibRaw 0.22.2 分别读取 [0x001B](https://github.com/LibRaw/LibRaw/blob/b93f6e45c194f5df9b02a43b1af9a54b4f41f33f/src/metadata/nikon.cpp#L462-L470)和 [0x0045](https://github.com/LibRaw/LibRaw/blob/b93f6e45c194f5df9b02a43b1af9a54b4f41f33f/src/metadata/nikon.cpp#L586-L592)。不能把两种文件内边距重复相加。

## RawTherapee 两项滤波各选哪些行

[首代 Z6 原始提交](https://github.com/RawTherapee/RawTherapee/commit/26f8cde2f5e61bdc65e71bfe4e9a2fe816b94f97)和[本次核查的内置参数](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2127-L2132)均写 `pdaf_pattern = [0,12]`、`pdaf_offset = 32`。[配置注释](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L103-L106)从顶行 0 起算。实际计算用的是传入滤波器的数组行号。[数组装载](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimage.cc#L1388-L1396)可能已使用左、上边距。本文只在数组原点一致的假设下把修正范围投到同一张表中，未运行 RawTherapee 处理这三张原片。

**暗部条带的行噪声滤波。** [RawPedia 的 Nikon 段落](https://rawpedia.pixls.us/preprocessing/)说的是行噪声滤波器的 PDAF 水平方向。[入口](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimagesource.cc#L1738-L1754)限 Bayer 且须启用行噪声修正。内核按[四个奇偶平面](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/cfa_linedn_RT.cc#L157-L173)分别运算，再按[原图行号混合](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/cfa_linedn_RT.cc#L258-L271)。对 Z6，[权重函数](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L134-L162)以 12 为周期。行号从 32 起的稳定部分如下。

| y 除以 12 的余数 | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 行噪声混合权重 | 0.2 | 0 | 0 | 0 | 0.2 | 0.5 | 0.8 | 1 | 1 | 1 | 0.8 | 0.5 |
| 另一项亮线检测会检查 | 否 | 否 | 否 | 否 | 否 | 否 | 否 | 是 | 是 | 是 | 否 | 否 |

权重为 1 只表示取处理缓冲区的值。[边缘和亮度保护](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/cfa_linedn_RT.cc#L231-L240)可能使它保持原值。顶部也有例外，C++ 的负数余数不等于 Python 的正模。第 8、20 行权重为 1，但第 9、21 行为 0。直接从后面的周期向前循环填充会算错。

**亮线检测。** [PDAF lines filter 入口](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimagesource.cc#L1654-L1678)走[另一段循环](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L261-L296)。从 32 起按 12 步进，每个中心另检查上下各一行，跳过最外缘。[像素判据](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L209-L258)从绿色位置出发，与四个对角绿样本比较，满足成组异常条件才会标记邻域。被检查的行数与实际被改动的行数不同。

### 怎样核对枚举

用固定提交的 `pdaflinesfilter.cc` 第 134–167 行和 261–303 行，在独立 C++17 小程序中保留原权重函数和标记循环。令 `markLine` 只记录收到的行号并返回 0，关闭详细打印，省去像素与阈值处理。分别以 2672、4040 为输入高度，按 y 递增逐行输出下列六个数，逗号分隔、无表头、LF 换行。保留源文件的 `[0,12]`，只有权重对照组尝试其他偏移。

~~~text
height,y,weight_at_32,weight_at_33,weight_at_34,markLine_calls_at_32
~~~

[独立 Python 枚举](../afnight/row_coords.py)与编译所得的 6712 行文本逐行一致。权重文本只用 0、0.2、0.5、0.8、1。整段 SHA-256 为 `53992a7efee69d098cf456e9bb394604dd0bd27fd7d2d8038d27fff083a1c278`。这两种高度是检查循环边界的输入。没有新增照片，也没有加载完整的 RawTherapee。

[结果表](../examples/rows/coords.csv)中 `weight32`、`control33`、`control34` 是示例行的权重，`nonzero32`、`full32` 计入顶部例外，`mark_centers32` 和 `mark_visits32` 只计亮线检测路径。4040 行时有 334 个标记中心，访问 1002 行。2672 行时有 220 个中心，访问 660 行。**把偏移假设为 32、33、34，三者对余数 9 的内部行都给满权重。** 仅知道这一组有异常，无法选出唯一的修正偏移。

## 事后对照两组同为满权重的蓝位

[原始统计表](../examples/rows/phases.csv)中，`B,h1` 使用同一蓝平面左右相邻样本，等价于文件数组横向各隔两列。对每个保留块，先求 `|2B − 左蓝 − 右蓝|` 的中位数，加 0.5 后取自然对数。下表“与其余五组相比”沿用[主分析](../examples/rows/primary.csv)的口径。最后一列是看到结果后新增的同块比较。

| 样本 | 余数 9 与其余五组相比的降幅 | 余数 9 直接与余数 7 相比的降幅 |
|---|---:|---:|
| Z5II 7745，FX | 27.03% | 26.98% |
| Z5II 7744，1:1 | 26.73% | 26.74% |
| Z5II 7746，DX | 27.03% | 27.02% |
| Z6 3582，单张参考 | 21.09% | 20.97% |

记六组中第 j 组的平均对数为 Lⱼ，表内 `log_contrast` 为 Cⱼ，即 Lⱼ 减去另外五组的平均。六组共用同一批块，因此 L₉ − L₇ = 5(C₉ − C₇)/6。直接降幅为 `100 × (1 − exp(5 × (C9 − C7) / 6))`。它比较加过 0.5 的块中位数的几何均值，不代表像素亮度、解析力或对焦成功率变化。此处没有重复检验或独立验证的含义。

## 哪些证据还缺失

- [尼康 Z5II 规格](https://onlinemanual.nikonimglib.com/z5II/en/specifications_379.html)确认相位与反差混合 AF。273 和 299 是 FX 照片模式下不同区域模式可用的对焦位置数。无法由此计算物理相位像素数、遮罩方向或测距频率。
- [DPReview 的 Z6 测试](https://www.dpreview.com/articles/6705906050/nikon-z6-image-quality-and-dynamic-range-impress-but-not-without-caveats/)在深阴影观察到 12 行条带。Bill Claff 的[滤波分析](https://photonstophotos.net/GeneralTopics/Sensors_%26_Raw/Sensor_Analysis_Primer/Energy_Spectra_and_Filtering.htm)在首代 Z6 的蓝位报告水平低通迹象。他的[另一项频谱比较](https://photonstophotos.net/GeneralTopics/Sensors_%26_Raw/Sensor_Analysis_Primer/Energy_Spectra_and_Repeating_Patterns.htm)在 Z6II 未见相同谱形。频谱、局部残差和肉眼可见条带回答不同问题。不能把一个指标的差异直接归因于相位像素。
- RawTherapee 对 [Z5II](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtdata/cammatrices.json#L4313-L4316)、[Z6II](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2134-L2137)、[Zf](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2193-L2206)有色彩矩阵或白位数据，在所查内置表未见它们的 PDAF 行参数。[Z 50 和 Z fc 的表头](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2144-L2146)对应[蓝位暗场注释](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2188-L2195)，不能引到相邻的 Zf 条目。机型[按名称匹配](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.cc#L903-L915)，另可有[用户配置](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.cc#L866-L897)。
- darktable 对应的 RawSpeed [Z5_2 条目](https://github.com/darktable-org/rawspeed/blob/b94b92bf65996b7364b1f62950578fefea1fd299/data/cameras.xml#L3874-L3891)列 RGGB、零裁切及黑白参考值。依[裁切规则](https://github.com/darktable-org/rawspeed/blob/b94b92bf65996b7364b1f62950578fefea1fd299/src/librawspeed/decoders/RawDecoder.cpp#L236-L267)，全零保留解码尺寸。darktable [拆出四个单色平面](https://github.com/darktable-org/darktable/blob/4d7d8759c2f69434f99aa93730d1bb0271abec30/src/iop/rawdenoise.c#L207-L241)后还进行开方和降噪。这里既没有从色表读取相位布局，也没有拿降噪后的结果复算 RAW 残差。
- 本次使用的 [LibRaw 0.22.2 HE 分支](https://github.com/LibRaw/LibRaw/blob/b93f6e45c194f5df9b02a43b1af9a54b4f41f33f/src/metadata/tiff.cpp#L2263-L2277)未列 Z5_2。[另一提交](https://github.com/LibRaw/LibRaw/blob/c0775147f3f6b8f5d92b62daec04f195c227740b/src/metadata/tiff.cpp#L2298-L2315)已列入，[逆变换](https://github.com/LibRaw/LibRaw/blob/c0775147f3f6b8f5d92b62daec04f195c227740b/src/decoders/nikonhe.cpp#L2686-L2731)重建红蓝时会组合邻绿和色差。HE、HE★ 和无损文件应分开检验。不要把软件支持的差别归结为传感器差别。

**若要为转换器提出改动，先确认可见缺陷。** 需要更多独立机身的原始无损暗场、平场、逆光及普通纹理对照。保留关闭滤波的基准，记录转换器版本和裁切前后的坐标。再分别核对行噪声滤波与亮线检测是否减少条带、是否损失无异常行的细节。当前没有足够依据提交 Z5II 行表或推断机身实时 AF 算法。

## 本地复算

在 `night-lab` 下用 Python 3.10 或以上运行，仅需标准库。第一条核对逐行摘要和随附的枚举表，另从已有统计表复算蓝位对照，不读取照片。若要另存枚举表可追加 `--out` 和新文件名。

~~~powershell
python -B -m afnight.row_coords --contrast
python -B -m unittest discover -s tests -p test_row_coords.py -v
~~~
