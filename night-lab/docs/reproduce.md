# 怎样复算这份研究

**只看报告，双击 [研究首页](../index.html) 即可。** 在浏览器中打开已解压的本地文件。不要直接在 ZIP 的预览窗口操作。工具入口见[使用说明](../README.md)，来源、贡献与公开边界见[交接清单](distribution.md)。网页上的交互演示和压缩表均可离线使用，外部链接及取档步骤需要网络。

## 验证层次

|想核对的内容|最低需要什么|能检查到哪一步|
|---|---|---|
|图表与分母|现代浏览器，支持 gzip 的表格查看工具可选|查看假设、增删计分条件、查看原始计数|
|聚合与边界|Python 及下方依赖，浏览器脚本测试另需 Node.js|组别、阈值、未知数范围、重复计数、表格重算。无法替代原输入复核|
|完整重放|指定版本外部工具，另备与清单匹配的公开输入|从来源重建读数、合成图像或逐时间步模型。公开的数值不能恢复原始照片|
|机身验证|记录实物型号、固件、设置，现场拍摄并独立盲评|限定到这一台机身、镜头、场景和操作。此次未完成这一层|

## Windows 环境

在包含 `af-lab` 与 `night-lab` 的父目录打开 PowerShell 7。两目录保持同级。受测环境为 64 位 Python 3.13.7，带 Tk。以下命令在父目录的 `private` 下新建虚拟环境，不修改系统包。已有可用环境可以直接使用。安装会从包源取文件。创建前确认目标 `private/venv` 为空或尚不存在。

~~~powershell
New-Item -ItemType Directory -Force -Path ./private/tmp | Out-Null
$env:TEMP = $env:TMP = (Resolve-Path ./private/tmp).Path
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:OMP_NUM_THREADS = $env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = '1'
python -m venv ./private/venv
$env:Path = (Resolve-Path ./private/venv/Scripts).Path + [IO.Path]::PathSeparator + $env:Path
python -m pip install -r ./night-lab/requirements.txt
python -m pip check
~~~

[依赖清单](../requirements.txt)固定直接使用的 Python 包，首版只需其中的 NumPy、Pillow。工作区中已安装这些库时，不要重复创建虚拟环境。Windows 的双击入口优先使用相邻 `private/venv/Scripts/python.exe`，否则使用 PATH 中的 Python。盲评工具可用 JPEG 或 PNG，读取 NEF 内嵌图和预检另需 ExifTool。将它放在 PATH 上，或设置 `AFLAB_EXIFTOOL` 指向可执行文件或 Perl 脚本。Perl 脚本需本地 Perl。实拍输出和临时文件请留在 `private` 中，不放入代码或演示目录。

## 最短核对流程

两套测试各自从项目根目录发现用例，不能在父目录只跑一次便按“0 个失败”验收。下面的 `Set-Location` 按顺序执行，后续命令默认位于 `night-lab`。代码使用全新输出目录，重复时另取名字。

~~~powershell
Set-Location ./af-lab
python -B -m unittest discover -s tests -v
Set-Location ../night-lab
python -B -m unittest discover -s tests -v
python -B -m afnight.transfer_stats --out ../private/transfer-counts
python -B -m afnight.transfer_prefix
python -B -m afnight.bounds --manifest ../af-lab/examples/blind/manifest.json --labels ../af-lab/examples/blind/labels.json --out ../private/blind-range
python -B -m afnight.tri_join --demo --out ../private/join-demo
~~~

- 测试清单中的 `skipped` 要单列。隔离解压时默认缺少原片、上游表格、公开图像库和另装工具，依赖它们的测试可能跳过。只看测试退出码不能说明完整重跑了全部原始数据。
- 对照 [transfer 汇总](../examples/transfer/summary.json)的主分母 5,010 段、157,103 个时刻、64 轮。短连拍检查覆盖 600 行逐场记录、24 行总表。两个人工评分相关示例使用合成标签，不用于评测试拍方法。
- 网页脚本测试会调用 PATH 中的 `node`。原始表格和交互页面仍可无 Node.js 打开。完整算法实验还应检查来源 SHA-256 和运行协议。文字或页面美化不应改动已保存的协议。
- 对渲染和数值试验，先重建到另一目录再比对。在不同系统上，压缩头、换行和浮点尾差可能不同。先比较解压后的表头、主键、计数、阈值附近样本和未判比例，再定位差异。这里不允许用“平台不同”直接跳过不一致。

## 从源档复算跨场预测

从 [Hermes 走廊项目](https://doi.org/10.34735/ped.2009.14) 取得[元数据](https://ped.fz-juelich.de/experiments/2009.05.12_Duesseldorf_Messe_Hermes/data/zip/2009unidirectional_open_metadata.json)与[完整轨迹 ZIP](https://ped.fz-juelich.de/experiments/2009.05.12_Duesseldorf_Messe_Hermes/data/zip/2009unidirectional_open_trajectories_txt.zip)。按下载文件原名放在 `../private/inputs/hermes`，不要解压。原始输入未随包附带。

~~~powershell
$source = '../private/inputs/hermes'
Get-ChildItem -LiteralPath $source -File | Get-FileHash -Algorithm SHA256
python -B -m afnight.transfer --source $source --out ../private/transfer-run --workers 2
python -B -m afnight.transfer_stats --run ../private/transfer-run --out ../private/transfer-tables
python -B -m afnight.transfer_prefix --source $source --out ../private/transfer-prefix
python -B -m afnight.warmup --source $source --out ../private/warmup
~~~

[另一批 BaSiGo 检验](transfer-site.md)使用单独一组来源与散列，不能把两个同名格式的走廊档案混用。[跨场主报告](transfer.md)列出输入差异、3 场缺档和第一版解析中断。原 JSON 散列应为 `34b4992ff11c631da957ff97215b1247912d2cbeb98097c325c7e8124a09b781`，ZIP 为 `dd57948f026440d1c0f0aa947e7ec474861c6a549d235d394fa1a6d8deb05a31`。部分程序可在源文件和协议完全一致时从已完成的分片恢复，应只对自己中断的同一次计算续跑。独立复现实验请用空的结果路径。

## 其他项目的输入边界

|实验|输入与复算入口|
|---|---|
|照片字段与文件格式|[连拍信息](burst56.md)的合成反例只需 Python、Pillow 与 ExifTool。另有 Perl 检查。[AFInfo 0402](afcompat.md)比较 Exiv2 0.28.9 和 ExifTool 13.68。[距离显示](infinity.md)与[像素位移](shift.md)需匹配的实拍文件或单列的合成对照。|
|Z5II、其他机型 RAW|[行周期](rows.md)、[并列修正](row-ties.md)、[频谱](spectral.md)、[坐标](geometry.md)分别列出文件 ID、散列和版本。主解析用 rawpy，交叉比较另取 dnglab。只用 CC0 子集时不要声称复核了媒体图。|
|Z8 连拍|从[首版审计](../../af-lab/docs/z8-audit.md)指定提交单独准备三份数据表，按[方向](z8-direction.md)、[预警](z8-prediction.md)、[混杂](z8-confounds.md)和[留跳规则](z8-policy.md)分别重算。未取得原始像素。|
|主体识别和眼位|[Forest](forest.md)以公开元数据复算覆盖，[复标](eye-review.md)演示只含合成图。[裁片](texture.md)和[重模糊](reblur.md)需另行取得难例输入。用真实图生成的盲评网页会嵌入真实像素。|
|离焦与抖动|[焦栈](stack.md)、[Bath 反例](reblur-bath.md)和[实拍运动模糊](motion.md)各有独立数据说明。读运动 RAR 需要可处理该格式的 bsdtar 或 tar。带 `--fetch` 的命令会联网。|
|三卡|[基础几何](tri-bench.md)、[衍射](wave.md)、[换参照](witness.md)、[固定重拍](reseat.md)以程序生成靶图。另有[三档间距](spacing.md)和[采样敏感性](spacing-check.md)，需要上述实测抖动数据。先读协议，再按各页命令重跑。|
|速度和延迟|从[理论上限](reachable.md)、[实测轨迹](reachable-data.md)、[速度试验](rates.md)、[起步限制](rates-bound.md)到[一阶响应](lag.md)、[四点提前](lead.md)及[噪声分析](lead-noise.md)。前四批的同场受试记录不可与后续 25 场混为一个盲测。|
|时间对齐|[编号板](sync.md)、[可见窗口](overlap.md)、[录像时间空隙](sync-limits.md)与[首次清晰](timing.md)可以使用合成记录。另有[论文曲线复读](timing_external.md)及[开源控制器对照](libcamera.md)，都没有采用尼康内部日志。|

## 重建阅读页

以下命令会更新本项目的派生 HTML。请在副本上运行，先保留想比较的旧版。请勿将真实盲评网页、标签或照片放在 `examples` 下。

~~~powershell
python -B -m afnight.row_view
python -B -m afnight.tri_compare
python -B -m afnight.transfer_view
python -B -m afnight.warmup_view
python -B -m afnight.home
python -B -m afnight.docs
~~~

最后一步把 README、docs 以及 examples 中的本地 Markdown 生成阅读副本。特别保留 [timing 演示](../examples/timing/reading.html)的原始命令输出目录，避免把阅读副本误当成另一项测量结果。其他交互工具和生成图见各页的独立说明。表中的所有模拟次数、像素和裁片均按各自统计单位理解，不能相加当作实拍样本量。
