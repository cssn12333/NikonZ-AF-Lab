# 绿框亮了，焦点在哪？

Nikon Z AF Lab v0.2.0 本地研究候选版，2026-12-13。请把 `night-lab` 和 `af-lab` 两个目录一起解压并保持同级。**双击 [index.html](index.html) 开始**，看报告和交互示例无需安装软件。页面使用本地文件，点击外部来源才会离开本地。

## 先回答视频里的问题

[第三期](https://www.bilibili.com/video/BV1tvC6zXETm/)提出全开光圈下亮绿框、眼部却不清晰的现象。[Z5II 的 a10 说明](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_focus_point_display_216.html)描述了相机判断合焦时的显示。要判断某一帧发生了什么，还要对上当时的显示、目标部位、实际曝光和成片细节。现有公开样本没有凑齐这些证据。其他机型的追踪日志、检测输入大小、对焦点坐标和照片中的结果码，各自能回答的问题不同。

|想先判断什么|最有用的观察|下一步|
|---|---|---|
|绿框能否预测清晰|Z8 表中，同框、同曝光、同距离码的 389 对里，按分数选能对应结果码 1 共 384 次，只按拍摄先后也有 385 次。来自 4 趟，不能据此估计准确率。|[逐趟反例](docs/z8-confounds.md) · [如何同步拍屏](docs/sync.md)|
|Z5II 有没有直接的文件证据|7 张无损 NEF 的蓝色位置在同一组行上残差最小。1 张未达预设幅度。这没有确定相位像素位置或实际测距区域。|[看 12 行图](examples/rows/explore.html) · [整数复算修正](docs/row-ties.md)|
|预测软件能补偿镜头速度吗|5,010 段真实行走配合虚拟相机，按全段曝光计分，含水平画外时刻。只给慢侧换算法，独立误差下领先 5.57 个百分点，相关误差下落后 4.68。两侧都换，原条件下慢侧仍落后 1.84。|[换条件试算](examples/transfer/index.html) · [分母与假设](docs/transfer.md) · [预热交互](examples/warmup/index.html)|
|纸靶能否判断跑焦方向|同一批几何零位模拟图，只换中央参考就有 404/576 次改判。实拍时要复查参考、光照、抖动和机位。|[切换五组试验](examples/tri-bench/explore.html) · [怎么布置](docs/tri-target.md)|
|哪一项能先贡献给开源项目|ExifTool 13.68 在部分 Nikon 连拍记录上漏报五个字段。已用 5 份完整文件和合成测试复现，另有一行候选补丁。|[复现与对照](docs/burst56.md) · [英文问题草稿](examples/burst56/report.md)|

[查开源项目与六期视频](../af-lab/docs/landscape.md)　·　[公开动态实拍评测](docs/external-afc.md)　·　[同名光圈读数](docs/aperture-data.md)　·　[AFInfo 0402 的两种点名](docs/afcompat.md)

## 有相机时，只做第一对就够试流程

暂按 Z5II 与 24–120 mm f/4 S 规划，先用 85 mm、f/4、固定机位和静止纸靶。实装机身、固件和镜头以记录为准。先试[合成盲评](../af-lab/examples/blind.html)，再看[第一对怎么拍](../af-lab/docs/field-guide.md)。若目标是人眼，静态纸靶只能先排查持续驱动、成像和评分问题。

1. 打印[平面靶](../af-lab/examples/target.html)。选定一个能看出细节差异的区域，固定光线、曝光和其他条件。另存试拍。确认松开 AF-ON 后，快门不会再次启动对焦。
2. 一个总目录下建 `MF`、`A01`、`B01`。分别放手动对好焦的 3 至 5 张参考、预对焦后持续按 AF-ON 的一趟、预对焦后松开的完整一趟。两趟起始条件保持一致。先用同规格 JPEG 试流程，原片另留。
3. 依次双击 [preflight.cmd](preflight.cmd) 和 [start.cmd](../af-lab/start.cmd)，都选总目录。[预检](docs/preflight.md)先查错组和缺片。盲评中先判固定纹理，无法判断就记未知，点“完成并揭示分组”，看到结果后再点“保存记录 JSON”。中途存档与最终文件名可能相同，分开放。
4. 双击 [review.cmd](review.cmd)，选择与盲评页同目录的 `manifest.json` 和已保存的评分 JSON。[查看未知帧能否改变结论](docs/bounds.md)。一对只验证流程，正式比较按趟配对，[预先规划数量](docs/power.md)。

两个人独立盲评时，请使用同一份盲评页，各自保存最终 JSON。双击 [raters.cmd](raters.cmd) 可[核对哪些照片在两人之间产生分歧](docs/raters.md)。

换到人眼时，请用[第二阶段人眼实验](docs/eye-field.md)，先看[联机软件和背屏的区别](docs/live-status.md)。同一次试验分开看虹膜和睫毛，目标眼先指定。拍摄实际光圈与仿真条件分别记录。

纸靶试验想核对颜色再加[实体编号板与背屏录像](docs/sync.md)。记录只能说明曝光附近抽到的颜色，[录像帧间可能漏掉变色](docs/sync-limits.md)。想核对方向再试[三卡](docs/tri-target.md)，另加 NEAR 和 FAR 两组参考。保存盲评后才运行 [tri.cmd](tri.cmd)，最后用 [join.cmd](join.cmd) [逐张对齐](docs/tri-join.md)。不要根据三卡输出倒改盲评。

## 交接和复查

- [复算与输入清单](docs/reproduce.md)列出 Windows 环境、无需原片的检查、需要另取的数据，以及结果目录。命令行入口按项目分开运行。首次安装及特定取档命令需要网络。
- [对外贡献与来源](docs/distribution.md)列明 6 个独立复现包及发布前待确认项。原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。示例中的像素为合成练习，数据表里另有公开资料的派生统计。
- [第一版入口](../af-lab/index.html)保留原版研究、评分器、说明和测试。优先采用增补报告中明确列出的修正。此次没有对用户相机做实测，没有改机、写入固件或取得 NX Studio 的逐帧官方标注。
