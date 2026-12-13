# 开源调研、软件复核与 Z50II 样本

[研究主页](../../README.md) · [正式调研](../../af-lab/docs/landscape.md) · [实拍指南](../../af-lab/docs/field-guide.md)

这些记录保存了研究选题、核对已有软件和追加样本的过程。软件版本、工单状态、资料可得性均以 2026-12-13 的调查为准。文中的拟议问题和英文草稿不代表项目维护者的结论。

## 哪些问题有了进一步证据

|研究问题|早期核查|可对照的后续材料|
|---|---|---|
|连拍起始字段为何整组缺失，距离为何显示无穷远？|[ExifTool 版本和已知讨论](upstream/exiftool.md)|[起始编号枚举](../../补充研究/ExifTool-first/README.md) · [版本复验](../../补充研究/Burst56-history/README.md) · [距离显示](../../night-lab/docs/infinity.md)|
|软件保留了哪些 AF 字节，两图比较时框属于谁？|[Exiv2 和 NFView](upstream/overlay.md)|[Exiv2 新旧版对照](../../补充研究/Exiv2-9547/README.md) · [分屏坐标推算](../../night-lab/docs/overlay-audit.md)|
|两个解码器为何相差一码，行周期是否等于测距位置？|[RAW 解码与坐标基准](upstream/raw.md)|[整数判号勘误](../../night-lab/docs/row-ties.md) · [行号与裁切](../../night-lab/docs/row-coordinates.md)|
|现有 JPEG 能否验证中小尺寸画布？|[151 份记录的尺寸筛查](upstream/medium.md)|[NFView 尺寸与裁切的合成对照](../../补充研究/NFView-size/README.md)|
|Z50II 记录有时是矩形、有时是位图，哪些程序能读？|[各软件机型分支](upstream/z50apps.md)|[24 个前缀与 7 份完整文件的离线核对](z50ii/README.md) · [位图列数实验](../../补充研究/Bitmap-columns/README.md)|

## 从最初的研究问题读起

[初版长篇调研](survey-2026-12-13.md)保留当时的开源项目对照、六期视频证据、Z8 帧对分析、Z5II 文件字段和实拍选题。文中的初步建议应结合后续复算阅读。尤其是 Z8 结果码与梯度分数之间的关系，还受[拍摄先后与镜位变化](../../night-lab/docs/z8-confounds.md)影响。

[Z50II 离线核对](z50ii/README.md)带可运行的合成测试、筛查分组、公开来源和文件摘要。无需照片即可检查点阵位序、矩形、边界和去重逻辑。复验原样本需要另备符合来源条件的文件。
