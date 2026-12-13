# Nikon Z AF Lab

**复用许可**　[原创代码 · MIT](LICENSE)　·　[研究报告、图表与原创数据 · CC BY 4.0](LICENSES/CC-BY-4.0.txt)　·　[第三方例外与署名示例](RIGHTS.md)　·　[引用信息](CITATION.cff)

**绿框亮了，曝光时指定的眼睛就一定清楚吗？** 这里把相机显示、文件里的对焦记录和照片锐度分开核对。项目包含 Nikon Z5II、Z50II、Z8 等机型的公开资料复核、跟焦仿真、元数据读取实验和实拍盲评工具。

[开源项目与六期视频核查](af-lab/docs/landscape.md) · [研究总览](night-lab/README.md) · [实拍操作](af-lab/docs/field-guide.md) · [补充研究](补充研究/README.md) · [复算说明](night-lab/docs/reproduce.md)

**公开衍生数据**　[数据仓库](https://github.com/cssn12333/NikonZ-AF-Data)收录 46 张 CSV，共 1,862 行。对照本研究快照时，请用[首批发布目录](https://github.com/cssn12333/NikonZ-AF-Data/blob/5ed3225acc08cc8c3cf64f795d73f70c4f6163a8/TABLES.md)。公开版独立保存，只含数值汇总、合成对照、方法说明和校验文件。

**复现与样本**　[研究补充材料](research/README.md)包含逐曝光记录、独立复算、软件核查和外部来源清单。[Z5II 样本库](https://github.com/cssn12333/NikonZ-AF-Samples)提供 11 份 CC0 NEF 和离线对焦框叠加页。无需样片也可用 `python -B research/check.py` 核对汇总。

## 如何阅读

在 GitHub 上，直接点下面各篇报告。要使用交互图，请[下载整份仓库](https://github.com/cssn12333/NikonZ-AF-Lab/archive/refs/heads/main.zip)，完整解压后双击根目录的 **`研究导航.html`**。查看本地报告和合成演示不需要 Python、相机或网络。

| 想验证的问题 | 目前的证据 | 报告 |
|---|---|---|
| 大光圈下前后移动 10 mm 会怎样？ | 85 mm、f/1.4、初始距离 2 m、焦位固定时，目标靠近 10 mm，薄透镜模型估算光斑直径约为 2.50 个 Z5II 大图像素。 | [交互计算与假设](补充研究/Eye-defocus/README.md) |
| 对焦结果码能代替锐度吗？ | Z8 公开表中有 389 对同趟匹配记录。按框内分数判断哪张结果码为 1，判对 384 对。只选较晚一张，判对 385 对。这些配对只来自四趟连拍。 | [Z8 时序与镜位](night-lab/docs/z8-confounds.md) |
| 更好的预测能补回镜头限速差吗？ | 用真实行人轨迹驱动模型。测距误差从相互独立改为前后相关，慢侧相对快侧从领先 5.57 个百分点变为落后 4.68 个百分点。 | [追焦模型](night-lab/docs/transfer.md) · [跨采集复核](night-lab/docs/transfer-site.md) |
| 同一段对焦数据为什么有不同点名？ | 19 份公开位图共 613 个点次。Z5II 的 23 列和 Z50II 的 21 列分别与样本结构相符。点群的形状也有可能误导判断。 | [点阵与反例](补充研究/Bitmap-columns/README.md) · [Exiv2 对照](补充研究/Exiv2-9547/README.md) |
| 软件画框时怎样区分缩放和裁切？ | 7 份真实 JPEG、20 份 NEF 和 42 项合成尺寸对照，复核 NFView 的元数据及读图函数。GUI 和机内回放仍待核验。 | [框的位置与宽高](补充研究/NFView-size/README.md) |
| 连拍字段为何一起消失？ | ExifTool 13.51 到 13.68 都可复现。在 13.68 的 39,996 条合成记录中，原版漏读 2,498 条，隔离试验副本全部读对。 | [最小复现](补充研究/ExifTool-first/README.md) · [版本对照](补充研究/Burst56-history/trial.md) |

这些证据尚不能确定特定机身“绿框糊眼”的原因。曝光附近的框色需要配对记录，照片清晰度需要独立盲评。仿真参数和合成输入不代表尼康固件实测。项目没有修改相机固件。

## 用自己的照片做一次对照

先看[静止目标试拍流程](af-lab/docs/field-guide.md)。把[空白记录表](templates/实拍记录.csv)另存到仓库之外。在同一实验目录内建 `MF`、`A01`、`B01`，分别放入手动参考、预对焦后持续按 AF-ON 和预对焦后松开的照片。一次只改一个条件。

Windows 下可依次运行 `night-lab/preflight.cmd`、`af-lab/start.cmd` 和 `night-lab/review.cmd`。安装与外部工具要求见[运行说明](night-lab/docs/reproduce.md)。需要核对背屏颜色时，另看[同步记录](night-lab/docs/sync.md)和[人眼实验](night-lab/docs/eye-field.md)。

## 验证和下载

- [主研究 v0.2.0](release/NikonZ-AF-Lab-v0.2.0.zip)包含同级的 `af-lab` 和 `night-lab`，请保留目录关系。[主包及 6 份专项包的 SHA-256](release/SHA256SUMS-v0.2.0.txt)。
- [补充包 01](补充研究包/NikonZ-AF-Supplement-01.zip)含六项补充研究。[ExifTool 英文稿和无照片测试](补充研究包/ExifTool-Burst56-first-contact.zip)可以单独取用。[补充包 SHA-256](补充研究包/SHA256SUMS.txt)。
- 原研究环境具备外部材料时，两组测试共通过 669 项。从 Git 导出干净副本复测，通过 652 项，另有 17 项需要未随包分发的样片、上游表或外部工具，按测试条件跳过。原报告中的 RAW 并列计数请结合[勘误](night-lab/docs/row-ties.md)阅读，专项包使用 v1.1。
- 原始报告保留当时的版本与试验范围。Exiv2 新分组、Z50II 实拍位图和新版投稿建议优先查看[后续核验](投稿前先看.md)。

## 来源和使用范围

研究快照日期为 2026-12-13。仓库未包含个人实拍、真实评分记录、外部图库原件、模型权重、第三方二进制程序或固件。派生数值和引用保留来源，参见[首版来源](af-lab/docs/reuse.md)和[分发边界](night-lab/docs/distribution.md)。原始 ZIP 保留打包时的文字与校验值，其中的原创内容同样适用[按材料划分的授权](RIGHTS.md)。尚未向上游提交问题或补丁。
