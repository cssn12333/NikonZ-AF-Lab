# Nikon Z AF Lab

照片自动对焦的公开数据复核、仿真和配对盲评工具。v0.1.0 候选版，2026-12-13。没有连接相机或写入固件。示例里没有个人相机的连拍。

**双击 [index.html](index.html) 开始。** 解压后用浏览器打开，不需启动服务器。网页内容都在本地，查看外部来源才需要网络。[研究现状与六期视频核查](docs/landscape.md)说明了其他项目做到的程度。

| 想看什么 | 入口 | 已有证据和限制 |
|---|---|---|
| 同框仍有清晰度波动吗 | [Z8 交互复核](examples/z8/explore.html) · [报告](docs/z8-audit.md) | 上游 34 趟 1,651 帧。复算公开指标，未取得这批 Z8 的像素。 |
| 框究竟画在哪里 | [Z5II 坐标图](examples/z5/map.html) · [报告](docs/z5-metadata.md) · [在原片上叠加](docs/z5-overlay.md) | 11 份公开原片、287 条置位记录。全部为 AF-A，无 NX 回放真值。 |
| 预测在急停后会怎样 | [逐帧仿真](examples/sim/explore.html) · [模型与留出结果](docs/simulation.md) | 7 个场景、6 种策略，其中一种预知未来。参数都是假设。 |
| 如何比较持续按与松开 | [合成盲评](examples/blind.html) · [实拍操作](docs/field-guide.md) · [复算](docs/score.md) | 仅支持静止目标。先看指定细节，再看元数据。[整图梯度可以排反](docs/metric-check.md)。 |

## Windows 起步

本次在 Windows、Python 3.13.7 64 位、Tk 8.6、NumPy 2.5.1 和 Pillow 12.3.0 上测试。双击 `start.cmd` 选择包含 MF、A01、B01 等子目录的总目录，拖选一块目标纹理。双击 `check.cmd` 跑测试。两个入口使用 PATH 中的 `python`。如果已装好依赖，无需再安装。

新环境可在项目根目录打开 PowerShell，选择安装到相邻的私有目录。以下安装命令会访问包源。使用已有 Python 3.13 和自带的 Tk。

~~~powershell
python -m venv ../private/venv
../private/venv/Scripts/python.exe -m pip install -r requirements.txt
../private/venv/Scripts/python.exe -m aflab.burst
~~~

本机有直接可用的 Python 时省略虚拟环境即可。只使用虚拟环境时，两个 cmd 文件会优先使用上面路径中的解释器。想读取 NEF 或 MakerNote，可安装 [ExifTool](https://exiftool.org/) 并放到 PATH，或把 `AFLAB_EXIFTOOL` 指向可执行文件或 Perl 脚本。Windows 版如带 `(-k)`，按工具说明更名为 `exiftool.exe`，配套文件夹一并保留。开发工作区还支持相邻 `private/tools/Image-ExifTool-13.68/exiftool` 加 Perl。没有 ExifTool 也能直接盲评 JPEG/PNG。

## 可复算的最短路径

在 `af-lab` 根目录执行。命令均不需要联网。运行前换成未占用的结果目录。盲评页和标签复算拒绝覆盖旧结果，其余汇总程序可能更新生成物。

~~~powershell
python -m unittest discover -s tests -v
python -m aflab.z5 --out ../private/outputs/z5
python -m aflab.sim --out ../private/outputs/sim
python -m aflab.sim_holdout --out ../private/outputs/sim
python -m aflab.metric_check --out ../private/outputs/metric
python -m aflab.burst demo --out ../private/outputs/try-demo
python -m aflab.score --manifest examples/blind/manifest.json --labels examples/blind/labels.json --check-csv examples/blind/labels.csv --out ../private/outputs/recount
~~~

最后一行复核随包演示的自动按键记录，和自己生成的新会话分开。生成真实会话时，可用 `python -m aflab.burst prepare ../实拍输入 --out ../private/outputs/run01 --box 2800 1850 320 320`。四个数是转正图上的左上角和宽高，只是例子。建议在窗口中选取实际目标。

### 需要上游数据的复核

以下两个 `--fetch` 是显式联网选项。去掉即只检查本地文件。Z8 是固定提交的三份表。Z5II 是 11 份 CC0 NEF，合计 159,340,608 字节。文件放到仓库外，均校验 SHA-256。没有上游表时 Z8 的快照集成测试会跳过，合成测试仍可运行。

~~~powershell
python -m aflab.z8 --data ../private/data/z8 --out ../private/outputs/z8 --fetch
python -m aflab.z8_view --data ../private/outputs/z8
python -m aflab.z5_fetch --out ../private/work/rawcheck --fetch
python -m aflab.z5_overlay --source-dir ../private/work/rawcheck --out ../private/outputs/z5-overlay
~~~

单独运行 `python -m aflab.z8_view` 或 `python -m aflab.sim_view` 会用随包汇总重建交互页并更新同名示例。`python -m aflab.docs` 用可选的 Python-Markdown 3.9 从本目录的可信 Markdown 源文档重建阅读版。测试与分析不需要它。

## 共享前

见[来源和分发说明](docs/reuse.md)。原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。请保持 `private` 和所有实拍输入在项目外。实拍盲评页本身含照片裁片，揭盲前也一样。完成一次实验后只共享经授权并检查过的必要材料。
