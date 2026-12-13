# 0x0056 偏移 12 能证明正在做像素位移吗

**不能把字节值 1 当作跨机型的充分证据。** 两份可公开复查的完整原片分别提供了时间和拍摄设置上的反例。按原版 ExifTool 13.68，它们都显示 `PixelShiftActive=Yes`。独立读取 Nikon MakerNote 的 0x0056 后，确认第 12 偏移字节的确为 1。争议在于字段解释，字节的读取结果一致。

[样本清单与哈希](../examples/shift/catalog.csv) · [机型汇总](../examples/shift/models.csv) · [两份反例](../examples/shift/counterexamples.csv) · [核验摘要](../examples/shift/summary.json) · [给上游的英文复核草稿，未发送](../examples/shift/upstream.md)

## 已有的独立研究

[kuolas/raw-files 的 PR #260](https://github.com/kuolas/raw-files/pull/260) 于 2026-12-01 合并，已指出偏移 12 在作者的 Z9 连拍里也会为 1。[项目的实测说明](https://github.com/kuolas/raw-files/blob/55e4ac199ad12190e099f078ae03b45e873730f8/docs/formats/nef/makernote-and-metadata.md#L2544-L2571)涉及 41 个公开样本和作者自有的 2,571 个 Z9 文件。公开部分与本研究的 41 份描述来自同一归档，未作为新增样本。私人样本只引用作者结论，未在本地验证。[Rust 实现](https://github.com/kuolas/raw-files/blob/55e4ac199ad12190e099f078ae03b45e873730f8/src/formats/makernote/nikon/metadata.rs#L195-L239)读取偏移 8 的四字节序号，没有用起始描述的低字节作有效性判断。本次复核补充整文件摘要、Zf 的手册对照及下文的漏报样例。

[像素位移阳性对照的后续调查](shift_positive.md)还比较了两个开源项目对 0x005E、0x0056 的联合判断。手头没有经过独立核验的原厂像素位移整组 NEF。

## 两份可复查的完整原片

| [raw.pixls.us](https://raw.pixls.us/) ID | 机型、固件记录 | 可独立交叉检查的证据 |
|---|---|---|
| [5147](https://raw.pixls.us/getfile.php/5147/nice/Nikon%20-%20Z%209%20-%208bit%208bit%20compressed%20%283%3A2%29.NEF) | Z9，01.00.k0 | [公开清单](https://raw.pixls.us/json/getrepository.php?set=all)标注 2022-02-05。尼康在 2023 年 9 月发布 Zf 时，明确说明它是[首款支持像素位移拍摄的尼康相机](https://www.nikonusa.com/press-room/z-f-wwa)。同一批 5146、5148 的偏移 12 也为 1。 |
| [6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF) | Zf，01.00.h0 | 机身记录 AF-C、机械快门、减震开。[Zf 手册](https://onlinemanual.nikonimglib.com/zf/en/psm_pixel_shift_shooting_150.html)说明像素位移采用电子快门，使用自动对焦时固定 AF-S，不能同时使用减震。同批 6886、6887 的这些字段也相同。 |

第一条依据是归档日期和发布历史，不依赖机身时钟。第二条联合三个独立字段，对照该型号手册。元数据可以反映设定而非实际执行过程，不能据此还原传感器运动。两份原片同时收到同一个肯定标签，足以说明仅凭该输出筛选真实像素位移序列会有风险。

整文件 SHA-256 与归档清单一致。两份完整 NEF 校验前缀后，再以 ExifTool 重读。白名单中的拍摄和连拍字段与只读头部一致。

| ID | 字节数 | 完整文件 SHA-256 |
|---|---:|---|
| 5147 | 35,592,704 | `e113deb305d84153b26251ce259d1f839be1f36b048cbe83a4548cbda806c0f5` |
| 6885 | 31,109,991 | `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15` |

## 45 份公开文件头的分组

清单选取 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 条目。在所用快照中取六款目标机型的 41 份 NEF，另选 Z6、Z5、Z6 II、Z7 II 各一份作格式对照。Z5II 的 11 份直接从前期已校验原片读取头部。其余 34 份按顺序限速读取，保留到完整 MakerNote 尾部为止。截取长度与前缀哈希均见清单。程序逐份检查前缀，另对上面的两份做整文件核验。未把前缀哈希当成整文件哈希。

| 机型 | 份数 | 无 0x56 | 偏移 12 为 0 | 偏移 12 为 1 | 有连拍描述 | 被原版漏掉的描述 |
|---|---:|---:|---:|---:|---:|---:|
| Z9 | 3 | 0 | 0 | 3 | 3 | 1 |
| Z8 | 3 | 0 | 3 | 0 | 0 | 0 |
| Zf | 3 | 0 | 0 | 3 | 3 | 1 |
| Z5II | 11 | 0 | 11 | 0 | 0 | 0 |
| Z50II | 9 | 0 | 0 | 9 | 9 | 0 |
| Z6III | 12 | 0 | 12 | 0 | 0 | 0 |
| 四款早期机型 | 4 | 4 | 0 | 0 | 0 | 0 |
| 合计 | 45 | 4 | 26 | 15 | 15 | 2 |

独立读取小端 TIFF → ExifIFD → Nikon Type 3 → 0x0056。仅解码前四字节为 `0100`、长度 16 的结构，偏移均为零基。交叉核对 0x0007 对焦模式、0x0034 快门模式、0x0089 拍摄模式和 0x001F 内偏移 4 的减震值。再与 [ExifTool Nikon.pm](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12299-L12363) 的数值输出对照。45 个头部都因刻意截短而有 `Bad SubIFD directory` 警告。完整 5147 另有 `[minor] Data too short for AutoCaptureOffset`，完整 6885 无上述警告。未知警告会导致复核停止。

### 哪些解释仍有可能

- 在有 0x0056 的 41 份中，偏移 12 与偏移 4 开始的四字节起始描述非空、`ShootingMode & 1` 两项判断均完全一致。15 份为 1 的记录中，14 份的序号恰为 1，另 1 份为 3。它不像简单的“已经到达第二帧”标记。
- 这批样本**没有任何一种机型同时覆盖两种取值**。不能区分连续释放模式、存在序列记录、拍摄类型标志或其他共同变化的状态。另一个菜单字段 `PixelShiftShooting` 仅在 12 份 Z6III 中读到，均为 0。其余缺失值不能当作菜单关闭。
- 0x0056 中的 1 也有可能在真正像素位移拍摄时出现。本次没有取得经独立确认且可自由复核的原厂像素位移序列。[Z8 手册](https://onlinemanual.nikonimglib.com/z8/en/psm_pixel_shift_shooting_156.html)和[尼康的 3.00 固件说明](https://www.nikon.co.uk/en_GB/learn-and-explore/magazine/gear/nikon-z8-gets-firmware-update-3.00)说明该机型能组合焦点变化和像素位移。当前 3 份 Z8 的固件记录只到 01.00.j0，无法检验源码注释中提到的 3.00 组合模式。核查时 ExifTool [相关论坛主题](https://exiftool.org/forum/index.php?topic=17835.0)显示论坛不可用，未用作证据。

下一步最有区分度的对照是在同一机身和固件上，分别取得单张、连拍模式下只触发一张、正常多张连拍、完整像素位移序列。若机身支持，再加普通焦点变化和两者组合。用独立的菜单记录和 NX Studio 对整组的识别核验正例。比较完整 16 字节、菜单字段和释放方式，保留零值与缺失值的区别。现阶段不建议重命名偏移 12，也不应因该值为 1 就剔除连拍。

## 偏移 4 低字节漏报是另一个独立问题

[提取器的条件判断](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12310-L12356)先检查偏移 4 的一个字节，再读取以同一位置为起点的 32 位描述。实际有描述的 15 份中，只有下面两份低字节为 0，原版 13.68 的五个连拍字段也恰在这两份全部空缺。

| ID | 偏移 4 的四个字节 | 起始号 | 顺序号 | 当前文件号 |
|---|---|---:|---:|---:|
| 5147 | 00 02 20 03 | 16 | 3 | 18 |
| 6885 | 00 05 20 03 | 40 | 1 | 40 |

全部 15 份满足“起始号 + 顺序号 − 1 = 当前文件号”。6 份 Z9/Zf 的起始类型码均为 0，9 份 Z50II 为 2。虽然 ExifTool 把类型 0 打印为 JPG，但归档中这 6 份都是 NEF 载体，不能据这个码断定当前文件或配对文件的格式。修正连拍起始描述的非空判断不需要先决定偏移 12 的含义。

## 离线复核

在 `night-lab` 目录运行。仅使用 Python 标准库及未修改的 ExifTool 13.68，默认路径为 `../private/tools/Image-ExifTool-13.68/exiftool`。也可用 `--exiftool` 指定该版本的 Perl 入口或 Windows 可执行文件。命令会更新输出目录中的三个同名统计文件。

```powershell
python -m afnight.shift --source-dir ../private/night/shift/headers --full-dir ../private/night/shift/full --out ../private/night/shift/results
python -m unittest discover -s tests -p "test_shift*.py" -v
```

没有两份完整原片时去掉 `--full-dir`，此时摘要不会声称已作完整校验。如需重建缺失头部，可显式追加 `--fetch`。只从固定站点按清单逐个请求，间隔至少两秒，按每个样本所需的前缀长度读取，校验通过才创建本地文件。程序不会自动下载完整原片。示例内只提供来源与校验清单、统计和两段必要的 CC0 字段，未放入原片或原始文件头。没有修改或联系上游。
