# RAW 两条上游问题的投稿前核查

> [研究记录索引](../README.md) · 本文记录 2026-12-13 的核查结果和拟议问题。涉及版本、讨论和反馈渠道的说法均以核查当日为准。另见[浮点并列计数修正](../../../night-lab/docs/row-ties.md)与[坐标基准](../../../night-lab/docs/row-coordinates.md)。

2026-12-13。此处对照已有实验、上游公开源码和讨论。本文所述环境与结果均指原实验。文中各段 Python 为复算说明，未在这次资料核对中重新解码。

| 优先级 | 适合问谁 | 建议保留的一个问题 |
|---|---|---|
| 1 | [dnglab / Rawler 的 Q&A](https://github.com/dnglab/dnglab/discussions/categories/q-a) | `analyze --raw-pixel` 在 14 位、恒等曲线的尼康 NEF 上，是否约定给出按默认方式加过抖动的整数，已有何种途径能取得抖动前的值？ |
| 2 | [RawTherapee 的 Q&A](https://github.com/RawTherapee/RawTherapee/discussions/categories/q-a) | Z 6 的 32 是在哪张参考图和哪一阶段的数组上定出的，指向单行还是条带中心？若没有具体的开发计划，也可选[项目列出的](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/README.md#L17-L29) [PIXLS.US 论坛](https://discuss.pixls.us/c/software/rawtherapee)问原始标定依据。 |

两题分开，各选一个渠道。优先级是本次判断。dnglab 仅需两个整数输入就能展示差异，RawTherapee 这批证据只支持追问历史校准依据。没有证据需要给尼康、LibRaw 或 Fornax 报错。若现有说明足够解决使用需求，可以到此为止。

## 一份公开输入，两个彼此独立的问题

用 [raw.pixls.us 的 CC0 样本 Z5II DX 7746](https://raw.pixls.us/getfile.php/7746/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%283%3A2%29.NEF)，存为 `7746.NEF`。核对[归档许可和摘要](https://raw.pixls.us/json/getrepository.php?set=all)。URL 带有自动生成的 `8bit` 字样，实际核对主 SubIFD 的 `BitsPerSample=14`、压缩号 34713、单条带、Nikon MakerNote `0x96` 的头两个字节 `46 30`，以及完整文件 SHA-256。无需上传 NEF、预览、原片头、机身标识或程序。

原实验为 Windows x64，Python 3.13.7、NumPy 2.5.1、[rawpy 0.28.0](https://pypi.org/project/rawpy/0.28.0/) 和 LibRaw 0.22.2。以下第一段生成两个检验共同使用的有符号整型数组 `A`。这里的 [`raw_image`](https://letmaik.github.io/rawpy/api/rawpy.RawPy.html) 取全幅存储网格，包含可能的边缘，不做旋转、裁剪、减黑、缩放或去马赛克。

~~~python
import hashlib, math
from pathlib import Path
import numpy as np
import rawpy

f = Path("7746.NEF")
assert hashlib.sha256(f.read_bytes()).hexdigest() == "ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8"
with rawpy.imread(str(f)) as r:
    assert (r.sizes.top_margin, r.sizes.left_margin) == (0, 0)
    assert r.color_desc == b"RGBG" and r.raw_pattern.tolist() == [[0, 1], [3, 2]]
    assert set(r.black_level_per_channel) == {1008} and r.white_level == 16383
    A = r.raw_image.astype(np.int32)
assert A.shape == (2672, 4000)
~~~

## 1. dnglab 已有相关提问，可补的是恒等表实例

**建议英文提问**

> Is `analyze --raw-pixel` intended to expose dithered samples on a 14-bit lossless Nikon NEF with an identity lookup table (metadata 0x4630)? Is there an existing way to read the pre-dither integers? I saw #862 on DNG linearization and Fornax’s NEF note. The small example below concerns an identity table only. No change to defaults or nonlinear curves is proposed.

[旧议题 #862](https://github.com/dnglab/dnglab/issues/862) 的末段已问能否在 `RawDecodeParams` 里关掉抖动，例子是 DNG 的 LinearizationTable。它已关闭，[合入的 #863](https://github.com/dnglab/dnglab/pull/863) 处理高端越界回绕。不能据此推断维护者已接受或否决这个选项。另见 [#943 的快照讨论](https://github.com/dnglab/dnglab/pull/943#issuecomment-6789406778)（陡曲线有符号基值）、[#934 中遇黑行首的更改](https://github.com/dnglab/dnglab/commit/280197fb7b8997238b6926eda10c9f8b5ed009af)（`imgop/raw.rs`）及 [#963](https://github.com/dnglab/dnglab/pull/963)（越表保护）。这些变更都不足以证明尼康恒等表已改成精确查值。[#939](https://github.com/dnglab/dnglab/issues/939) 比较支持范围和图像相似度，使用不同的开发快照，里面的 Z5II 高效率解码失败也要分开。不要另开“发现通用抖动”的重复 bug，也不要去溢出或 HE 议题追问这个例子。

[Fornax 的现有说明](https://github.com/Glatzel/fornax/blob/30d9629226c7030eeb4176515c2a817ed0e9a127/docs/reference/decoders/reference/nikon-nef.md#L189-L204) 已明确记载 Rawler 对恒等表也会给出原值或低一码，并用 D850 和 Z8 作逐样本比较。本地能补的是 Z5II 的确定坐标预测和故意给错起始状态的对照。没有据此推断压缩丢失、视觉损害或 AF 表现。

### 不用照片即可核对的算式

在长度 16384 的恒等表中，内点 `x` 有相邻差 `delta=2`，基值 `base=x-1`。写出 `r=s & 2047`，则 `out=base+floor((2*r+1024)/4096)`。以同一内点 1008 为例，若调用前 `r=1535` 得 1007，若 `r=1536` 得 1008。两个端点 0、16383 的 `delta=1`，基值为本身，最终保持原值。这里是两个独立的单步输入，未假设实际状态等概率，也未假设它们相邻。实拍文件的迭代次序见下。

- 原测为 [v0.8.0](https://github.com/dnglab/dnglab/blob/ae01bcb2d0f8a74f9dfbb9f7b5c7e315c8e668b7/rawler/src/decoders/nef.rs#L602-L690)，[建表和取样](https://github.com/dnglab/dnglab/blob/ae01bcb2d0f8a74f9dfbb9f7b5c7e315c8e668b7/rawler/src/bits.rs#L215-L255)。[LibRaw 0.22.2](https://github.com/LibRaw/LibRaw/blob/0.22.2/src/decoders/decoders_dcraw.cpp#L839-L944) 的同类路径按曲线直接取值。此处 LibRaw 是数值参照，没有原始光电值真值。
- 本次只读核对 [main 的 NEF 代码](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/src/decoders/nef.rs#L733-L815) 与 [查表函数](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/src/bits.rs#L208-L250)。判断恒等表的重要条件是这条压缩解码分支的版本首字节 `0x46`。样本同时满足次字节 `0x30`。现有防护改变了一些越界情形，上述区间内的公式仍适用。没有运行 main，不能声称对主线做过整文件复测。
- [现行 CLI](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/bin/dnglab/dnglab-lib/src/analyze.rs#L77-L91) 使用默认解码参数。[旧参数](https://github.com/dnglab/dnglab/blob/ae01bcb2d0f8a74f9dfbb9f7b5c7e315c8e668b7/rawler/src/decoders/mod.rs#L161-L165) 只有图像索引，[当前结构](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/src/decoders/mod.rs#L159-L166) 另有 `verify_digest`。[README 的选项表](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/README.md#L203-L237) 没有说明 `--raw-pixel` 的精确整数语义。只在所查路径未见开关，保留向作者询问其他入口的余地。
- [当前回归入口](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/tests/rawdb/mod.rs#L1792-L1796) 已列三份 Z5II 的 1:1、DX、FX 无损用例。[校验](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/tests/common/mod.rs#L125-L136) 比较默认解码得到的样本内存字节与[历史 MD5](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/tests/common/mod.rs#L75-L80)。改变默认值可能影响快照。该摘要与原片 SHA-256 及大端 PGM 文件的摘要分属三个对象。RawDB 的 DX 网址在本轮仅请求响应头时返回 HTTP 403，未确认上游用例与 7746 等文件相同，也未运行其测试。

### 7746 的无附件复算

在第一段之后，使用可信的 [v0.8.0 发行包](https://github.com/dnglab/dnglab/releases/tag/v0.8.0)。原实验的 [Windows x64 ZIP 摘要](https://github.com/dnglab/dnglab/releases/expanded_assets/v0.8.0) 为 `d3add6b71568bf5f7938468b0b40a0ee1eaec01e0057fe78dcc453188010be9a`，项目[注明 Windows 不在正式支持范围](https://github.com/dnglab/dnglab/blob/ae01bcb2d0f8a74f9dfbb9f7b5c7e315c8e668b7/README.md#L20-L28)。下例假定程序在当前目录。直接读标准输出二进制，[v0.8.0 单通道整数分支](https://github.com/dnglab/dnglab/blob/ae01bcb2d0f8a74f9dfbb9f7b5c7e315c8e668b7/bin/dnglab/dnglab-lib/src/analyze.rs#L55-L67) 输出 [PGM 大端 u16](https://github.com/dnglab/dnglab/blob/ae01bcb2d0f8a74f9dfbb9f7b5c7e315c8e668b7/rawler/src/analyze.rs#L265-L271)，65535 是容器上限。主线的[写入函数](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/rawler/src/imgop/develop.rs#L248-L256)已换位置。这里不比较成品 DNG、`process-raw`、缩略图或 JPEG。

~~~python
import os, subprocess
exe = Path("dnglab.exe").resolve(strict=True)
pgm = subprocess.run([exe, "analyze", "--raw-pixel", f],
                     stdout=subprocess.PIPE, check=True,
                     env=dict(os.environ, RAYON_NUM_THREADS="1")).stdout
header, sep, buf = pgm.partition(b"\n")
assert sep and header == b"P5 4000 2672 65535" and len(buf) == 2*A.size
D = np.frombuffer(buf, dtype=">u2").reshape(A.shape)
diff = A - D
print(A.size, np.unique(diff, return_counts=True))
~~~

按 **LibRaw 减 dnglab**，10,688,000 个样本中 2,671,874 个为 0，8,016,126 个为 +1，其他差值计数为 0。只给这三个数就能回答最窄问题。若需核验每一处差异，继续以下两步。

1. 在未经转码的 TIFF 结构中，从首个 IFD 的 `0x014a` 枚举 SubIFD，选 `0x0103=34713`、`0x0102=14`、`0x0117` 为有效单条带字节数的主平面，读取 `0x0111` 指向处的前三个**数据**字节。`s0 = int.from_bytes(这三个字节, "big")`，与 TIFF 字段本身字节序分开。不可从预览、PGM 文件开头或已解码数组取种子。头部版本另由 `IFD0 → 0x8769 → ExifIFD 0x927c → Nikon 内部 TIFF（从 MakerNote 起点偏移 10 字节）→ 0x96` 核对。
2. 将 `s0` 作为以下函数的 Python 整数参数。每点先判别再推进，跨行不重置，端点照样推进，不拟合任何样本。`mismatches(s0)` 应为 0，`mismatches(s0 ^ 1)` 为 4,006,195。后者只翻转初态最低位，原片和参照整数都不变。

~~~python
def mismatches(s):
    errors = 0
    for x, observed in zip(A.flat, diff.flat):
        expected = int(0 < x < 16383 and (s & 2047) < 1536)
        errors += int(observed != expected)
        s = 15700 * (s & 65535) + (s >> 16)
    return errors
~~~

实际既有核算使用等价的分块递推。11 份 14 位文件中，两个解码结果逐点完全一致的文件为 **0/11**，按上式复原差异的文件为 **11/11**。其中 7 份 Z5II 的蓝位残差降幅变化最大 0.221559 个百分点，7746 从 27.026269% 变为 26.943281%。这能排除在这些文件上必须靠这一步抖动才会出现下述残差差异。不能外推到非线性曲线、其他压缩模式、任何照片一定无视觉影响，或所有 dnglab 输出路径。

## 2. RawTherapee 可问的窄问题

**建议英文提问**

> For the Nikon Z 6 entry [0, 12], offset 32, which calibration image and row coordinates were used to place the pattern? Was 32 chosen from the center of a visible shadow band or from another reference? I understand the zero-based convention and the difference between the two filters. A Z5II blue-site residual minimum at full-mosaic y mod 12 = 9 cannot determine that offset. I have no RawTherapee before/after evidence and am not proposing a profile change.

[配置说明](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L103-L106) 明写传感器最上行为 0，重复模式相对 `pdaf_offset` 定义。原草稿宽泛的“原点是什么”已经有部分答案。[最初 Z 6 提交](https://github.com/RawTherapee/RawTherapee/commit/26f8cde2f5e61bdc65e71bfe4e9a2fe816b94f97) 与[现行表](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/camconst.json#L2127-L2137) 给出 [0,12] 和 32，提交差异没有说明标定依据。现行内置 [Z5II 条目](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtdata/cammatrices.json#L4313-L4316) 提供色彩矩阵，核查的内置 `camconst.json` 未见该型号的 PDAF 行表。用户配置可能不同。

- [RawPedia 对旧版 5.5 的说明](https://github.com/RawTherapee/RawPedia/blob/e2c56c717192f6203ae652c4ae072ad1698bf4ad/content/Preprocessing/index.md#L54-L76) 将 Z 6、Z 7 暗部条带明确归入 `Line noise filter → Horizontal only on PDAF rows`。`PDAF lines filter` 是另一项独立功能。旧说明不能当成当前全部机型的支持清单。现行源码仍[分开调用](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimagesource.cc#L1654-L1667)这条标记路径与[行噪声路径](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimagesource.cc#L1738-L1754)。
- 行噪声路径使用 [`rowblender(i)`](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/cfa_linedn_RT.cc#L258-L271) 混合处理前后的内部数据，`i` 从 0 开始。若[取得的模式为空](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L141-L186)，这个**特定方向**返回权重 0。模式非空时，32 及 31、33 均满权，距离 2、3、4 行权重依次为 0.8、0.5、0.2。满权只规定最后的混合比例，处理值可能与原值相同。另一条[标记路径](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L261-L296)检查中心及其相邻行，从[绿位判据](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/pdaflinesfilter.cc#L209-L258)出发，检查到也不代表改了这个像素。
- [解码器的 raw2image 路径](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimage.cc#L979-L991)、[边缘调整](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimage.cc#L1074-L1100)、[边缘重新赋值](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimage.cc#L1262-L1269)和 [Bayer 复制](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/rtengine/rawimage.cc#L1388-L1396) 都会影响坐标解释。不能单靠最后一段 `row + top_margin` 或组合 JPEG 裁切推断 `raw_image` 与内部数组必然同号。需要指定解码后端、裁切以及参考平面。
- 即使假设共同 RGGB 原点，32 本身是 R/G1 行，31、33 分别是含蓝位的余 7、余 9 行。在内部稳定区，偏移 32、33、34 都可使余 9 满权。C++ 负余数使顶端并非简单循环，32 的行权重在 y=9 和 21 为 0。本地 24 个蓝位样本的边缘剔除已经避开这两行。DX 顶部偏移 684 恰是 12 的倍数，无法区分文件原点和物理原点。
- [Photons to Photos 的先行研究](https://photonstophotos.net/GeneralTopics/Sensors_%26_Raw/Sensor_Analysis_Primer/Energy_Spectra_and_Filtering.htm) 已描述 Z 6 每 12 行蓝色位置的水平低通特征。[#4880](https://github.com/RawTherapee/RawTherapee/issues/4880) 涉及 Z 7 的早期支持，[#6687](https://github.com/RawTherapee/RawTherapee/pull/6687) 涉及 Z 50 的崩溃修复。[论坛上的 Z6II 复制表项尝试](https://discuss.pixls.us/t/nikon-z6ii-color-issue/23758/6) 是色彩问题的临时办法，不能用来验证 Z5II。

### 7746 的无附件复算

只需最开始的 `A`，不使用 dnglab。以蓝平面每隔一行一列取样，水平相邻蓝位在原始网格相距两列。图块首行从蓝平面第 24 行起，每次前进 48 行，所以块内 `j=0…5` 正好对应完整 RAW 行号除以 12 余 1、3、5、7、9、11。以下循环采用每个保留图块相同权重。

~~~python
B = A[1::2, 1::2]
scores, pair = [], []
strict = ties = 0
for y in range(24, B.shape[0] - 24 - 48 + 1, 48):
    for x in range(24, B.shape[1] - 24 - 48 + 1, 48):
        l, c, r = [B[y:y+48, x+i:x+i+48] for i in (-1, 0, 1)]
        ok = np.logical_and.reduce([(q > 1040) & (q < 0.95*16383)
                                    for q in (l, c, r)])
        h = np.abs(2*c-l-r)
        groups = [h[j::6][ok[j::6]] for j in range(6)]
        if min(map(len, groups)) < 192:
            continue
        m = [float(np.median(g)) for g in groups]
        if np.median(m) < 2:
            continue
        v = [int(2*z+1) for z in m]
        a, b = v[4]**5, math.prod(v[:4] + v[5:])
        strict += int(a < b)
        ties += int(a == b)
        scores.append(math.log(a/b)/5)
        pair.append(math.log(v[4]/v[3]))
def pct(xs):
    return round(100*(1-math.exp(sum(xs)/len(xs))), 6)
print(len(scores), strict, ties, pct(scores), round(pct(pair), 2))
~~~

预期 `1040 943 0 27.026269 27.02`。第四个数比较余 9 对其余五组的几何平均，最后一个数只对余 7，是事后分析。`2m+1` 只用在这项整数残差、普通中位数、加 0.5 后比较对数的统计中。用 Python 大整数严格判小，平手仍进总分母。此例平手数为零。百分比是局部残差的相对降幅，与相机合焦率、锐度百分比、物理相位像素位置无换算关系。

如需复核其余输入，换掉首段文件名、完整 SHA-256 和形状。以下四份均使用同一黑白电平和相位定义。

| 公开文件与定位 | SHA-256 | 宽×高 | 严格同向 / 保留图块 | 余 9 对五组 | 余 9 对余 7 |
|---|---|---|---:|---:|---:|
| [7745 Z5II FX，选择余 9](https://raw.pixls.us/getfile.php/7745/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%283%3A2%29.NEF) | `387d613e1f81e43a704bc349d7c64ef297880a8f306b001baf8be39856c532de` | 6064×4040 | 2230 / 2542 | 27.03% | 26.98% |
| [7744 Z5II 方幅，固定余 9](https://raw.pixls.us/getfile.php/7744/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) | `133d8a624f2d39769dec3cb9e7b9ae81971ae8787b5e8d0675bc6ecd27ddef4b` | 4048×4040 | 1518 / 1681 | 26.73% | 26.74% |
| 7746 Z5II DX，固定余 9，链接见首段 | `ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8` | 4000×2672 | 943 / 1040 | 27.03% | 27.02% |
| [3582 Z 6，独立选出余 9 的对照](https://raw.pixls.us/getfile.php/3582/nice/Nikon%20-%20Z%206%20-%2014bit%2014bit%20lossless%20compressed%20%283%3A2%29.NEF) | `c079345fc93f53a4f0d322f8ddaae505f920c36015f25b58befccaa61db1af31` | 6064×4040 | 2293 / 2479 | 21.09% | 20.97% |

三份 Z5II 来自同一归档批次。其余八份 HE / HE★ 在原测环境未成功解码，不计为阴性。另四份非本次投稿素材只有 3/4 达到原定标准，一份降幅 4.86%。勘误后的严格同向率为 DK-04 66.08%、PB-01 61.30%。外部材料不附图或头部，不将场景差异归因给 ISO 或机身。没有可见条带和实际滤镜前后对照，不建议直接提交 Z5II 配置。若维护者确实需要进一步判断，优先找权利明确的独立平场、暗场与可见条带阴影样本，登记解码器和裁切原点，检查开关前后的条带、细节代价及无条带对照。

## 投稿前最后核对

- 首帖只需英文问题、公开 7746 链接及散列、环境、对应的复算步骤和数字。向 dnglab 提问时保留 #862、Fornax 引用，向 RawTherapee 提问时保留原 Z 6 提交、RawPedia 和 Z 6 先行研究。移除依赖本地相对路径的文字。无需复用上游代码、附片或提供测试包。
- 讨论区和 issue 状态会变化。核查覆盖两个仓库当时的默认分支、已列出的历史议题及少量关键词检索，包括 `PDAF`、`Z5_2`、`Z 6`、`banding`、`dither`。匿名 GitHub 搜索触及速率限额，未完成穷尽检索。不能以没有搜到完全同题断言首发。若准备发出，先核对新增讨论、当前版本和链接。
- [RawTherapee 的开发建议](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/CONTRIBUTING.md#L4-L19) 鼓励针对最新开发代码反馈并先讨论，当前问题不适用[打不开或色彩错误的模板](https://github.com/RawTherapee/RawTherapee/blob/ed85e6628fdc7a7ef305cb8c32c7075f70111abf/.github/ISSUE_TEMPLATE/camera-support---color-calibration.md#L10-L13)。[dnglab 贡献规则](https://github.com/dnglab/dnglab/blob/acf1cf0602ff06c9ee1cbcca39f4bccb86ecc9e1/CONTRIBUTING.md#L1-L41) 对正式 PR 另有许可、理解和维护能力要求。此处没有补丁或 PR。
- 实验依据见[行特征](../../../night-lab/docs/rows.md)、[勘误](../../../night-lab/docs/row-ties.md)、[坐标核查](../../../night-lab/docs/row-coordinates.md)、[逐点差异](../../../night-lab/examples/rows/dither.md)及[对应表格](../../../night-lab/examples/rows/)。
