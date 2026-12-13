# 来源和分发说明

原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。完整文本见主仓库的 LICENSE 和 LICENSES/CC-BY-4.0.txt。

[许可全文、适用范围与引用示例](https://github.com/cssn12333/NikonZ-AF-Lab/blob/main/RIGHTS.md)

| 材料 | 来源和处理 |
|---|---|
| Z8 聚合数据 | [Tony-Liu217，固定提交](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/tree/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official)。上游仓库标示 GPL-3.0。仅随包提供本次独立计算的统计表及展示，原始三份表留在包外。复用前核对上游数据与代码的具体授权。 |
| Z5II 最小字段 | [raw.pixls.us](https://raw.pixls.us/) 对应记录标为 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。[夹具](../examples/z5/fixtures.json)保留来源链接、哈希、AFInfo2 及少量字段。没有照片、原始文件头、缩略图、经纬度和设备序列号。 |
| 模型、盲评和梯度反例 | 由本项目生成的虚拟轨迹与测试纹理。随包的标签按自动测试按键顺序填写，用于核对输出，不能当作摄影师评价、真值或实验数据。 |
| 依赖与工具 | [Python](https://www.python.org/)、[NumPy](https://numpy.org/)、[Pillow](https://python-pillow.org/)、[ExifTool](https://exiftool.org/) 和可选 [Python-Markdown](https://python-markdown.github.io/) 均另行安装。本包未捆绑第三方程序、固件或视频。 |

公开前按以下顺序检查。

1. 从干净解压目录跑单元测试，按报告中的命令复算。核对数据来源、版本和统计筛选。记录失败例、排除理由与缺失值。
2. 只挑选确定可公开的文件。真实 `review.html`、`manifest.json`、逐帧表、浏览器下载、原片、原始日志、路人面孔、个人路径、机身编号和精确拍摄时间均不默认公开。即使去除 EXIF，画面本身也可能识别人或地点。
3. 要给第三方项目反馈坐标差异时，先查应用最后显示的画面和官方回放。随附[英文复核草稿](../examples/z5/issue-draft.md)只是一份待核对的问题描述。
4. 再分发时保留所用材料的许可和署名，复查上游条款。保留所有限制说明，避免把仿真性能数字写成真机改进承诺。
