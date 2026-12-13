# 授权范围与署名

© 2026 cssn12333 · [项目首页](README.md) · [引用信息](CITATION.cff) · [来源与改动记录](night-lab/docs/distribution.md)

**Original software is available under the [MIT License](LICENSE). Original research writing, figures, synthetic examples and dataset contributions are available under [CC BY 4.0](LICENSES/CC-BY-4.0.txt). These grants cover only rights held by the project. Third-party content retains its original terms.**

## 按取用的内容选择许可

|想复用的内容|适用的许可与做法|
|---|---|
|原创程序、脚本、测试、启动器、网页的界面代码和样式|[MIT](LICENSE)。可以修改、嵌入其他项目、再发布或商用。分发副本或实质部分时，保留原版权及许可声明。|
|原创研究报告、教程、图表、合成测试图、评分模板、实验设计的文字表述|[CC BY 4.0](LICENSES/CC-BY-4.0.txt)。可以翻译、节选、重绘、再发布和商用。对外分享时按下方示例署名并说明改动。|
|原创数据汇编中的可许可权益，包括仿真输出、对照表和统计结果|同样采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。不对单纯事实、公共领域内容或依法无需许可的使用增加限制。|
|混合内容，如含图表或样例的交互式 HTML|程序与界面代码按 MIT，报告和数据按其各自许可。完整转发时可同时附上本页、`LICENSE`、`LICENSES/CC-BY-4.0.txt` 和涉及的上游说明。|

两种许可都允许继续研究和商业使用。它们分别适用于不同内容。单独使用受 MIT 许可的程序，无需为论文或软件增加额外的引用条件。随软件提供的独立研究报告和数据按表中的内容类别授权。

本说明适用于仓库中 `af-lab/`、`night-lab/`、`research/`、`补充研究/`、`templates/` 及根目录的原创内容。`release/` 与 `补充研究包/` 下原始 ZIP 中的相应原创内容适用同一授权。旧包为保留可核验的历史哈希未重打包。包内“尚未选定许可”等文字记录打包时的状态，使用当前授权时请一并取得这里的许可文本。

## 署名示例

对外分享 CC BY 4.0 材料时，请保留已有的作者、版权、许可和免责声明等适用信息，给出来源及许可链接，标明修改并保留之前的修改说明。可以用适合媒介的方式呈现。署名并不表示原作者为衍生项目背书。

> © 2026 cssn12333，依据 [NikonZ-AF-Lab 逐次追焦模拟](https://github.com/cssn12333/NikonZ-AF-Lab/tree/main/research/simulation)重绘，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。节选两个场景并改为折线图。

请按实际使用的文件和修改替换示例。为了让研究结果可以复算，建议另记提交号、表名和输入版本。引用软件可使用 [CITATION.cff](CITATION.cff) 中的信息。

## 第三方材料与例外

本项目仅授权自己有权许可的部分。已有署名、来源链接、第三方代码和数据各自的许可继续有效。下表列出容易混淆的几处，出处和处理方法详见[来源记录](night-lab/docs/distribution.md)、[外部输入清单](research/sources/README.md)和各实验的具体说明。

|材料|来源与处理|
|---|---|
|[ExifTool 候选补丁](night-lab/examples/burst56/presence.patch)以及试验脚本引用的上游语句|原始上下文取自 [Nikon.pm 13.68](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12309-L12314)，© 2003–2026 Phil Harvey，按[与 Perl 相同的条款](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/README#L159-L164)提供（Perl Artistic License 或 GPL）。本项目为 `BurstFlag` 增加一行 `Format => 'int32u'`。本项目对该补丁的贡献也可按相同上游条款使用。MIT 不替换上游上下文的授权。该说明同样适用于 ZIP 里的副本。|
|[电调透镜读图数据与重绘](night-lab/examples/timing_external/README.md)|Daisuke Iwai、Hidetoshi Izawa、Kenji Kashima、Tatsuyuki Ueda、Kosuke Sato，[2019 年论文图 1b](https://doi.org/10.1038/s41598-019-48900-z)，© The Author(s) 2019。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本项目对原图重新读数、计算相位并重绘。|
|鸟眼标注与焦点栈|© 2026 [forest-bird-af contributors](https://github.com/aoyukkk/forest-bird-af/blob/e448bc11ad3d65b71c721482e33cc94fafb5ab5b/LICENSE) 的元数据、Joe Knapper / University of Bath 的 [USAF 数据](https://doi.org/10.15125/BATH-01063)各自按 CC BY 4.0 提供。本项目分别重算覆盖和匹配统计，以及灰度裁片的清晰度指标。鸟类照片和其他焦点栈的条件需看各自来源。|
|[Z8 观测](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/tree/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official)、[Hermes](https://doi.org/10.34735/ped.2009.14) 和 [BaSiGo](https://doi.org/10.34735/ped.2013.6)|本项目给出统计比较与模拟结果。上游 Z8 仓库标注 GPL v3，未另行确认数据目录的单独授权。本项目不对上游原始表、单条记录、运动轨迹或影像授予新许可。|
|其他软件、官方文档、论文、视频及评测样片|引用、公开链接或实验输出不改变上游材料的权属。外部依赖、原始读数和来自第三方的片段沿用各自条款。|

另见 [NikonZ-AF-Data](https://github.com/cssn12333/NikonZ-AF-Data#许可与署名) 与 [NikonZ-AF-Samples](https://github.com/cssn12333/NikonZ-AF-Samples#许可与引用)。样本库中的 11 份 NEF 和相应缩略图沿用来源的 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)，归档链接与哈希见[样片清单](https://github.com/cssn12333/NikonZ-AF-Samples/blob/main/manifest.csv)。
