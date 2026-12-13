# 寻找尼康像素位移的原片阳性对照

**尚未取得可独立核验的原厂像素位移 NEF 组。** 找到一份 Z8 拍摄者的详细字段记录，以及两套第三方软件共有的联合筛查条件。对已有的 164 次拍摄复算，单看 0x0056 的偏移 12，有 42 次读到 1。再加上 0x005E 的模式要求，其中 39 次不通过、3 次缺少该块。本次只复算共同条件，未比较两套软件的实际输出。缺少真阳性，无法估计漏检率。

[已有反例](shift.md) · [本轮脱敏汇总](../examples/shift_positive/summary.json) · [只读复算](../afnight/shift_positive.py) · [构造测试](../tests/test_shift_positive.py)

## 搜到的材料有哪几层证据

1. **官方流程。** [Z5II 手册](https://onlinemanual.nikonimglib.com/z5II/en/psm_pixel_shift_shooting_162.html)描述了像素位移拍摄的 NEF 序列、自动对焦时固定 AF-S 及与减震、焦点变化等功能不兼容的条件。[NX Studio 帮助](https://www.nikonimglib.com/nxstdo/onlinehelp/en/merge_pixel_shift_pictures_53.html)说明选取序列中的一张后可识别整组。手册没有公布下列字节含义。
2. **作者自报的 Z8 序列。** [GitHub 问题 #17](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17)描述单组 4 张、2 秒延迟、0 秒间隔，列出各帧模式和序号，还提供末帧完整的 16 字节 0x0056。按连拍描述复算，起始编号 2841、类型 2、末帧序号 4、偏移 12 为 1。作者使用了非原厂版本，明确未附原片。[维护者的首轮回复](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17#issuecomment-6540292700)用构造数据重现了读取起始编号的问题，[后续回复](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17#issuecomment-6651886656)提到用另外两组验证。这些信息可作为定位测试方向的旁证。
3. **两个开源实现。** [Z8 项目的元数据检查](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/8ef50cbc30fce8a0633eed94e04a4a051d036e07/z8pixelshift/src/group.c#L82-L103)和 [cNEFX 的元数据读取](https://github.com/ChrAlpha/cNEFX/blob/5ee473e215a1fe042a64c50c9773cabf4cc45ad1/src/metadata.cpp#L123-L136)均同时检查 0x005E 与 0x0056。两者可能沿用共同资料，不能当作两次独立拍摄实验。[cNEFX 的样片检索记录](https://github.com/ChrAlpha/cNEFX/blob/5ee473e215a1fe042a64c50c9773cabf4cc45ad1/research/pixel-shift-capture-search.json)也说明当时未找到能公开下载核验的 Z8 整组原片。这里只检查公开文档、问题及文件格式相关源码，未运行第三方固件或操作相机。
4. **其他公开材料。** 以 Z5II、Z8、Zf、Z6III 与 NEF、Pixel Shift、原始序列、作例下载等组合，查了中英日德文网页和 GitHub 议题。[Z5II 的用户报告](https://forum.dxo.com/t/support-for-nefx-files-z8-zf/37081)、[Z8 的实拍分析](https://www.photoartfromscience.com/single-post/pixel-shift-shooting-analysis-of-the-nikon-z8)和 [Z6III 的示例](https://www.reddit.com/r/nikon_Zseries/comments/1gl9xyv)描述合成结果或分析过程，未在这些公开页面找到能核对拍摄方式的源文件组。未获取付费、受限或需登录的数据，未联系作者。NEFX、转换 DNG、成片 JPEG、屏幕截图和模拟文件都未充作原始 NEF。检索截至 2026-12-13，范围有限。

## 哪些字段值得一起保存

下列偏移以各自块开头为零。只适用于当前能读到的 Nikon Type 3 小端、类型 7、版本 `0100`。联合条件只提取两套实现共有的初筛部分。

| 块 | 读取条件和候选解释 |
| --- | --- |
| 0x0056，16 字节 | 4–7 为一整项连拍起始描述，8–11 为组内序号。按 [ExifTool](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12310-L12363) 取字节 12。另记 12–15 整个小端数是否为 1，两项不要混同。 |
| 0x005E，28 字节 | 两个实现都要求偏移 4 为 1、2、3、4，对应 4、8、16、32 帧，同时要求上行的字节 12 为 1。Z8 项目再校验偏移 5 的次序，8 帧组预期为 1–4、17–20。记录实际值是否也符合普通的线性编号，保留反例。 |
| 0x0054，20 字节 | 4–19 按两组有符号分子、无符号分母读取。Z8 项目要求分母都是 256。该字段早在更旧机型就出现，非零分子本身不能说明进行了像素位移。 |

[ExifTool 的 Nikon 标签表源码注释](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L2203-L2213)对 0x005E 提出过与衍射补偿相关的解释。该处未给出本次目标型号的确定映射。后续应专门在普通拍摄中改变衍射补偿设置，防止同一标签跨代复用或不同块长度造成误读。

## 本地材料能排除什么

复用 [45 份 CC0 前缀清单](../examples/shift/catalog.csv)与 [154 份媒体前缀索引](../examples/gallery/headers.csv)，重算前缀摘要和三个块的内容。已配对的 35 对媒体 JPEG 与 NEF 在这三个块上一致，只保留 JPEG 一次。CC0 材料不与第三方媒体样本重复计载体。下表描述观测，缺失与零分开。

| 样本 | 拍摄数 | 0x0056 字节 12 为 1 | 0x005E 缺失 | 0x005E 版本后全零 | 联合条件满足 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CC0 | 45 | 15 | 10 | 35 | 0 |
| 评测媒体 Z5II | 119 | 27 | 0 | 119 | 0 |
| 合计 | 164 | 42 | 10 | 154 | 0 |

42 个读数 1 中，39 个有 0x005E 但版本后的内容全零，另 3 个没有该块。两套软件的联合条件在这批资料里会筛掉前 39 个，缺块的另列为不可比较。164 份都有 0x0054 的两处分母 256，155 份至少一个分子非零。没有任何通过独立菜单记录核验的阳性，因此这些数字只能比较筛选结果。

## 最小的同机对照

使用原厂 Z5II、同一固件、脚架、静物、稳定照明、RAW 无损、同一画幅与曝光。固定 AF-S 或手动对焦，主动关闭减震。每次开始前拍下菜单、释放方式与张数设置，独立记录哪一组是哪种拍摄，尽量按不同顺序重复三轮。不要根据要检验的字节反向给文件贴标签。

| 组别 | 条件 | 可检验的问题 |
| --- | --- | --- |
| 普通单张 | 先后开关衍射补偿，各拍一张 | 0x005E 是否也跟随这个设置 |
| 普通连拍 | 以连拍模式只触发一张，另连续拍至少四张 | 字节 12 跟随释放方式、组内次序，还是要求多张 |
| 确认像素位移 | 选择单组，分别拍 4 和 8 张，保留每个原始 NEF；有条件再加 16 和 32 张 | 模式码是否为 1–4，8 张后半段的编号是否发生跳变 |
| 缺帧对照 | 仅在另外的副本目录少放一帧 | 组内序号不连续能否被发现，原片保持不变 |
| 其他序列 | 另拍普通焦点变化。Z5II 不组合两种模式 | 普通多帧功能是否也触发候选标记 |

逐组用 NX Studio 记录能否自动识别整组、识别帧数和能否成功合成。菜单与实际操作记录是第一层证据，NX Studio 可能依赖相同元数据，只作交叉检查。若一组确认阳性不符合联合条件，或普通连拍满足联合条件，应保留可复现的失败条件。不同机型、固件和压缩模式分开报告。

## 离线运行

在 `night-lab` 下运行。第一条执行 6 个纯构造测试，第二条重算公开材料的汇总。第三条用于将来的一次本地采集，参数指向只含同一次拍摄的 1–32 份源 NEF 目录。每份只读前 1 MiB，遇到缺失、截断、版本不符或疑似已合成文件时保留缺失或报错。程序不联网，不写照片，不输出文件名、机身序列号、拍摄时间、起始文件号或原始头。输出 JSON 可用 `--out` 写入新文件。

```powershell
python -m unittest discover -s tests -p test_shift_positive.py -v
python -m afnight.shift_positive --archive-dir ../private/night/shift/headers --media-dir ../private/night/gallery/long
python -m afnight.shift_positive --trial-dir ../private/night/shift/trial01
```

`complete_indices_only` 仅表示同机型、同模式和起始描述下序号覆盖预期范围。未校验机身身份、时间、载荷完整性和物理移动。无法证明文件都来自同一机身，也不保证符合某一合成软件的全部检查。不要用它替代实拍标签。
