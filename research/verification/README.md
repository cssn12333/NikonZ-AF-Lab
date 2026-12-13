# 独立复算与交叉验证

同一个问题换一种写法，结果还一致吗？这里保留了追焦、RAW 行统计、鸟眼标注和连拍字段的第二种计算方法。复算可能与主程序共享输入、筛选标准或部分函数。它能检查实现差异，不能增加实拍样本量。

## 先做一次离线检查

在仓库根目录执行以下命令。只用 Python 标准库，建议 Python 3.11 以上。请保留默认的断言检查，所有命令都不要加 `-O`。

```powershell
python -B research/verification/check_published.py
```

[检查程序](check_published.py)核对 25 场逐场命中、两组鸟眼计数和各运动模型汇总的分母。完整重算需要自行准备[原始输入及其校验值](../sources/README.md)。本批验证采用 Python 3.13.7、NumPy 2.5.1、rawpy 0.28.0。程序不联网。

## 运动轨迹上的虚拟追焦

从 [Hermes 走廊实验](https://doi.org/10.34735/ped.2009.14) 取得[元数据](https://ped.fz-juelich.de/experiments/2009.05.12_Duesseldorf_Messe_Hermes/data/zip/2009unidirectional_open_metadata.json)和[轨迹压缩包](https://ped.fz-juelich.de/experiments/2009.05.12_Duesseldorf_Messe_Hermes/data/zip/2009unidirectional_open_trajectories_txt.zip)，保留原名放在仓库旁的 `hermes` 目录。元数据也可命名为 `metadata.json`。轨迹留在 ZIP 内，程序校验两个文件的 SHA-256，只读入所需成员。原始资料归档与署名见[主研究分发说明](../../night-lab/docs/distribution.md)。

每条命令的第一个参数为输入目录，第二个为尚不存在的输出目录。重跑时换一个输出位置。除限速程序仅需标准库外，其余运动实验使用 NumPy。

```powershell
python -B research/verification/motion/transfer.py ../hermes ../audit/transfer
python -B research/verification/motion/prefix.py ../hermes ../audit/prefix
python -B research/verification/motion/rates.py ../hermes ../audit/rates
python -B research/verification/motion/verify_lag.py ../hermes ../audit/lag
python -B research/verification/motion/verify_lead.py ../hermes ../audit/lead
python -B research/verification/motion/warmup.py ../hermes ../audit/warmup
```

|检查对象|核验内容|本批结果|
|---|---|---|
|[跨场主条件](motion/transfer.py)|用最小二乘法拟合历史读数，以匀速脉冲叠加求一阶响应。独立筛选、计算和计分，不导入主程序。|[25 场逐场表](results/transfer_by_run.csv)和[合并结果](results/transfer.json)覆盖 5,010 段、157,103 个曝光时点。原计划 28 场，档案缺 3 场。|
|[连拍开头](motion/prefix.py)|复用上行独立实现，事后重算前 1–12 张累计表现。|两种入组条件共 [24 行](../../night-lab/examples/transfer-prefix/prefix.csv)，全部相符。|
|[指令限速](motion/rates.py)|用有理数时钟和倒数物距检查 0.28、0.56 m⁻¹/s 两个限速值。|[2,304 行及 512 个相位组合](results/rates.json)，含 288 行离线最优上界。|
|[响应滞后](motion/verify_lag.py)|重新构造取样、测距误差、脉冲和曝光时刻。|[55,296 条计数记录](results/lag.json)，含 780 项配对比较。|
|[预测提前量](motion/verify_lead.py)|复用滞后复核中的投影和脉冲响应，独立计算预测，另查突然停止的反例。|[13,824 条计数记录](results/lead.json)，含 195 项配对比较。|
|[开始跟踪的时刻](motion/warmup.py)|沿用主模型的控制与测量函数，另以每秒 28,000 刻度重建时序。|[850 行复核](results/warmup.json)，每行比较 21 项。|

逐场表的 `ok` 为通过筛选的段数，`shots` 为每轮曝光时点。`secant` 表示两点外推后按限速接近目标，`lead4` 表示最多四点拟合、提前 31.25 ms，`28` 和 `56` 是上文两种限速。`_in` 只算目标在水平画幅内的时点，`_first` 只算每段首张。`pp` 用慢侧 lead4 减快侧 secant 的命中数，再除以 `shots × 64` 乘 100。`matched_pp` 将两边都换成 lead4。主条件是 85 mm、f/1.8、7 张/秒、30 ms 读数延迟、31.25 ms 响应常数和独立测距误差。大约 +5.57 个百分点的差异仅适用于这个跨方法对照。

## Z5II 无损 NEF

[严格计数程序](raw/exact.py)默认只要求[公开样本集](https://github.com/cssn12333/NikonZ-AF-Samples)中 7744、7745、7746 三份无损文件。按相邻同色值重算蓝位组残差，以整数积比较避免对数舍入对平手的影响。另以独立实现检查 96 像素同色块的第 16 个频点和分行相等计数。需要 NumPy 和 rawpy。

```powershell
python -B research/verification/raw/exact.py ../NikonZ-AF-Samples/nef
```

- 三份文件分别有 1,518、2,230、943 个块严格低于对照。对照[更正表](../../night-lab/examples/row-ties/primary.csv)及[频谱研究](../../night-lab/docs/spectral.md)。解码值随行号变化不能直接定位物理测距像素。
- 可追加 `--extra ../reviews` 复查[四份评测样本](../../night-lab/examples/rows/checked.csv)，分散存放时可重复传入该选项。四份合计有 10 个平手，旧算法把其中 8 个列为负差。[追加样本更正表](../../night-lab/examples/row-ties/holdout.csv)保留差异。
- 可追加 `--dnglab ../tools/dnglab.exe` 指向自己安装的 dnglab 0.8.0。对 7746 的 10,688,000 个像素分别执行原始种子和翻转一位的对照。与解码器不同的像素数分别为 0、4,006,195。这个试验只验证这一份文件及指定解码路径。

## 鸟眼候选与标注

按 [forest-bird-af 固定提交](https://github.com/aoyukkk/forest-bird-af/tree/e448bc11ad3d65b71c721482e33cc94fafb5ab5b) 准备保留相对路径的元数据。[独立程序](forest/crosscheck.py)核验两份锁文件、目标计数表和输入摘要，只读 JSON、JSONL，不读取照片。采用项目原有的眼、头、鸟优先级。同类最高分优先，平分取文件中首个。眼位中心距任一眼标注不超过 4 像素计命中。

```powershell
python -B research/verification/forest/crosscheck.py ../forest-bird-af
```

[两组计数](results/forest.json)各含 500 张。难例与常规组分别有 49 和 330 次命中，其中 49 和 301 次框的坐标完全相同。标注与候选存在重合，不能视作独立实拍对焦准确率。原始资料署名与适用范围见[来源说明](../../night-lab/docs/distribution.md)。

## ExifTool 连拍字段

准备 Perl、Test::More 和[指定版本的 ExifTool 源码](../../补充研究/Burst56-history/versions.csv)，保留 `lib` 目录结构和发布版换行。只使用你信任的源码。下列两条命令任选一条。第一条接收单版源码根目录，第二条要求 `../readers/13.51/lib` 到 `../readers/13.68/lib` 均已备齐。

```powershell
python -B research/verification/burst/check.py ../exiftool-13.68 --version 13.68
python -B research/verification/burst/check.py ../readers
```

[复核脚本](burst/check.py)在系统临时目录创建单独的试验模块，原目录保持不变。测试前核对原模块与试验模块哈希，运行时核实实际加载路径。18 个版本的[专项断言](../../night-lab/examples/burst56/burst56.t)均由原版 14/18 变为试验版 18/18，[独立合成短例](burst/stand.pl)由 6/11 变为 11/11，详见[逐版对照](../../补充研究/Burst56-history/trial.csv)。只验证读取路径，未检验写回、用户拍摄分布或实际合焦表现。
