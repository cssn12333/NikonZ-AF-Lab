# 研究补充材料与独立复核

[主项目](../README.md) · [46 张衍生数据表](https://github.com/cssn12333/NikonZ-AF-Data) · [11 份 Z5II 样片与交互页](https://github.com/cssn12333/NikonZ-AF-Samples) · [外部输入清单](sources/README.md)

这部分补齐了从逐次实验记录到汇总表的计算过程。只想核查已有结果时，下载完整 Lab 仓库，用 Python 3.11 或以上版本在仓库根目录运行以下命令。它不联网，也不需要先取回原片。

~~~powershell
python -B research/check.py
~~~

[离线检查](check.py)会核对[文件摘要](SHA256SUMS.txt)，把模拟逐次记录汇总后与首版结果比对，检查点名与像素坐标，再运行数据表重建、独立复算结果检查和 Z50II 合成测试。需要从原片、运动轨迹或第三方软件重新执行实验时，按下表取得相应输入。

## 按研究问题阅读

|问题|材料与可核对的范围|
|---|---|
|第三方能否重新生成数据仓库？|[数据重建](data-build/README.md)从已保存的实验输出生成 46 张 CSV 和目录。可对照 [Data 首版](https://github.com/cssn12333/NikonZ-AF-Data/tree/5ed3225acc08cc8c3cf64f795d73f70c4f6163a8)，不需要还原整个实验环境。|
|抗误锁为什么会让主动换人更慢？|[逐次仿真](simulation/README.md)保留 18,816 条逐曝光记录和 2,640 条留出试验。按场景、种子、曝光相位、帧号对齐比较。|
|看图软件把同一个点画在哪里？|[Z5II 三张明细表](z5ii/README.md)用样片编号联查 11 份公开文件、287 条坐标与 16 个元数据字段。完整 NEF 与内嵌缩略图的 [HTML 叠加页](https://github.com/cssn12333/NikonZ-AF-Samples/tree/main/overlay)单独放在样本库。|
|不同实现能否得到同样的结果？|[独立复算](verification/README.md)覆盖追焦与限速、时延、预热、RAW 并列计数、鸟眼标注、18 版 ExifTool 读取对照。各项注明哪些数据或函数与主程序共用。|
|哪些软件问题已有证据？|[五篇上游核查](notes/README.md)和[原始长篇调研的整理版](notes/survey-2026-12-13.md)保留版本和后续结论的区别。|
|同一机型的区域模式足以判断字段结构吗？|[Z50II 专项](notes/z50ii/README.md)附 24 份文件头与其中 7 份完整样片的哈希、统计及离线核验程序。|

## 复现和引用

- [外部输入清单](sources/inputs.csv)包含 62 份输入的来源与本地复核摘要。[六期视频清单](sources/videos.csv)指向发布者原页。视频、评测原片、第三方源码发行包和原始轨迹均未打包。只有样本库中逐份核对标注的 11 份公开 NEF 被独立镜像。
- 旧报告和 `release/`、`补充研究包/` 下的压缩包保留形成时的版本。使用补充程序请下载[当前完整仓库](https://github.com/cssn12333/NikonZ-AF-Lab/archive/refs/heads/main.zip)。文内凡称“本机页面”的 Z5II 公开样片叠加示例，现在可以在样本库获取。
- 建议引用具体提交号、表名、输入清单和复算口径。复算重用了同一批输入，并未新增来自个人器材的实拍。上游各自的许可和署名见[分发说明](../night-lab/docs/distribution.md)。
