# 每次曝光时，焦位落在哪里？

[逐曝光记录](exposures.csv) 和 [留出试验明细](holdout_trials.csv) 是两组独立的合成试验。前者一行是一次虚拟曝光，后者一行是一对策略在给定随机种子与时钟相位下的计数。请勿把两张表的行数相加当作拍摄量。

## 从一对反例开始

固定同一组观测，比较 `cv5` 和 `guard5`。当背景短暂被误认成主体时，加入跳变检查把模拟命中率从 49.48% 提高到 84.64%。真正切换主体时，同一项改动又把命中率从 72.77% 降到 54.46%。可按 `scene` 选 `distractor` 或 `switch`，保留同一 `seed` 和 `phase_ms`，按 `frame` 对齐两条曲线。这样就能看见拒绝跳变从哪一帧开始起作用。

### exposures.csv

[配置](../../af-lab/examples/sim/config.json) 每个场景取 8 个随机种子、4 个曝光相位，每次拍 14 张。7 个场景乘 6 种策略，共 18,816 行。参照[策略和执行器定义](../../af-lab/docs/simulation.md)及[按场景汇总](../../af-lab/examples/sim/summary.csv)。

|字段|含义|
|---|---|
|`scene, policy, seed, phase_ms, frame`|场景、策略、种子、首张曝光相位和帧号。`future` 读取未来真值，仅供理想化对照。|
|`t_ms`|模拟曝光时刻，单位毫秒。|
|`sample_ms, observed_ms, ready_ms, arrival_ms`|最近到达命令的采样、最后接受观测、处理完成及到达时间戳，单位毫秒。首条命令未到达时留空。|
|`target_q, lens_q, true_q`|命令目标、实际模拟焦位与指定主体的倒数物距，单位 m⁻¹。|
|`error_q, status`|误差为 `lens_q − true_q`。绝对值不超过 0.004 m⁻¹ 记 `hit`，正向超限记 `near`，负向超限记 `far`。`hidden` 不计入可见分母。|
|`speed_only_max_hits`|该段在只考虑限速的情况下能达到的命中数上限，在多行重复，不能相加。|

### holdout_trials.csv

共 2,640 行。使用 `case_id` 连接[留出条件表](../../af-lab/examples/sim/holdout.csv)以取得场景、速度、遮挡时长、噪声和策略名称。`af_phase_ms` 是测距相位，`phase_ms` 是曝光相位。`all`、`post` 和 `first` 分别覆盖全部可见曝光、事件后可见曝光和事件后首张。`_n` 是各窗口分母，`_base` 和 `_test` 是基准与试验策略的命中数。分母为零时没有该项比较。重建一个条件的比例时先按条件分别求和，再用命中总数除以分母总数。

## 重算

在仓库根目录使用 Python 3.13 和标准库执行以下命令。建议给输出指定新目录，仿真程序会更新同名文件。

~~~powershell
Set-Location af-lab
python -B -m aflab.sim --out ../../sim-replay
python -B -m aflab.sim_holdout --out ../../sim-replay
~~~

这两张表只用于检验假设。相机没有参加上述实验，不能从这些数值推算任一具体机身或镜头的实际命中率。
