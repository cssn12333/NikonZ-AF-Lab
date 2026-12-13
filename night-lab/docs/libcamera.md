# 报告 Focused 时，刚才曝光的主体就一定清楚吗？

**不能只凭这个状态判断。** 在 Raspberry Pi 的一个公开实现里，连续自动对焦可以在同一次处理里报告 `Focused`，同时把新的镜头位置指令从 1.00 改到 2.50 屈光度。把相位输入只改一个单位，报告变为 `Scanning`，发出的目标位置仍是 2.50。另一组输入中，失去相位信号 20 次后，状态和位置指令一直没变。

这是对 [Raspberry Pi 的 libcamera 提交 9fe1678](https://github.com/raspberrypi/libcamera/commit/9fe1678b8ad5fbae875942b55b58ade23014194c)（标签 `v0.8.0+rpt20261104`）及其 [VC4 版 IMX708 参数](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/vc4/data/imx708.json#L686-L740)的隔离核验。实际编译了上游 C++ 的控制逻辑，给它输入合成统计量。25 组、475 次调用与独立 Python 复算逐行一致。下文的**曝光位置和误差另行假设**。没有运行完整驱动，也没有相机、镜头或照片参与。不能据此认定尼康采用相同判断。

## 同一个指令，两种报告

取普通速度、普通范围、连续模式。每例独立开始，初始指令 1 D（屈光度，按米计的对焦距离的倒数）。跳过 5 次初始化调用，随后中央 32 个测距格连续 4 次提供同一个非零相位，单格置信度 128，合并后为 120。看第 9 次调用。

|[输入名](../examples/libcamera/cases.csv)|相位|限幅前修正量 D|发出的新位置指令 D|报告|
|---|---:|---:|---:|---|
|small|−4|+0.013824|1.013824|Focused|
|stale|−32|+0.480|1.480|Focused|
|slew|−100|+1.500|2.500|Focused|
|over|−101|+1.515|2.500|Scanning|

[反馈计算](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L433-L474)先算 `v = −0.016 × 相位 × 置信度 / (置信度 + 8)`。绝对值小于 0.125 D 时，再乘 `(v/0.125)²`。修正量绝对值**大于** 1.5 D 时限幅并报告扫描中，若已在相应方向的范围边界则报告失败。等于 1.5 D 仍走报告合焦的分支。普通范围另有限制 0 至 12 D。`limit` 中第 16 次指令到达上限 12 D，第 17 次仍要求越界才报失败。

连续模式还有一个[同号条件](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L588-L626)。相邻相位乘积连续三次为正才执行反馈，从零开始通常需要四次同号非零相位。未满足时保留原报告。即使信号置信度足够，`zero` 连续给 20 次精确零相位仍为初始的 Scanning。`swing` 在已经报告 Focused 后交替送入 +160 和 −160，仍保留 Focused。它们是刻意构造的边界输入，不代表实拍常见频率。

## 什么情况下会继续等，什么情况下会重新搜索？

下面从进入相位反馈阶段后第一次连续低置信度输入算起。表中的次数指实际参与运算的调用。上层[可能跳过处理并合并旧元数据](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/common/ipa_base.cpp#L482-L517)，不能直接乘视频帧间隔推算实机毫秒数。

|模式与输入|首次转入对比度搜索|观测|
|---|---:|---|
|触发式 Auto，始终低置信度|普通第 6 次，快速第 4 次|直接进入粗扫，外部一直显示 Scanning|
|连续，已有可靠输入，场景统计不变|20 次内没有|无有效格 `stale` 与无网格 `absent` 均保持 1.48 D、Focused|
|连续，普通，前 5 次改变后复原|20 次内没有|`brief` 恢复时刚开始检查场景变化|
|连续，普通，对比度从 100 变 79|20 次内没有|`boundary` 恰好等于变化门槛|
|连续，普通，从 100 变 78 并保持|第 15 次|`contrast` 在第 6 次记变化为 1，到第 15 次为 10|
|连续，普通，只有红通道从 100 到 60|第 15 次|`red` 同样触发|
|连续，普通，前 10 次为 60，之后为 120|第 20 次|`moving` 第 11 次重新从 1 开始|
|连续，快速，从 100 到 60 并保持|第 11 次|`fast` 从第 4 次开始数到 8|
|连续，普通，从启动就没有可靠输入|第 15 次|`cold` 旧场景初值为零，恒定 100 也能触发|

[上游判断](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L615-L658)在连续模式下等低置信度达到门槛，再检查对比度或三个颜色平均值中是否有任意一项满足 `较小值 + 1 < 0.8 × 较大值`。检测到变化就替换参考并从 1 重数，之后若一直没再改变，计到普通 10 次或快速 8 次才开始搜索。已有可靠参考且始终没有变化时，单靠失测次数不会启动这里的搜索。恢复足够置信度能清空这两个计数。`recovery` 第 14 次低置信度时已数到 9，随后一次零相位但高置信度的输入就清空了计数。

这里的“保持”指这些例子中反馈指令没变。没有根据最后速度往前续推，也没有读取镜头实际到位信号。转入搜索的例子均在[远端起扫分支](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L736-L757)停止记录。没有测试扫完能否找回主体。关于持续外推的取舍，另见[独立遮挡模型](dropout.md)。

### 单格置信度和合并置信度有不同的门槛

[IMX708 的统计网格](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/cam_helper/cam_helper_imx708.cpp#L266-L287)为 16 × 12。这里仅用[默认中心权重与相位合并](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L313-L365)，中央 8 × 4 格等权。单格低于 16 不计，通过的先截到 512 再减 8。加总后除以全部 32 格，小于 1 则相位与置信度都置零，达到 8 才可用于相位反馈。

这两个门槛之间还可能累积同号次数。`partial` 前四次只让 15 格给出置信度 24、相位 −32，合并后为 7.5。第五次增到 16 格，置信度恰为 8，直接把 1.000 D 改到 1.256 D。此前四次没动镜头，却已经积累了相位方向。

## 把曝光误差单独算出来

[接口定义](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/libcamera/control_ids_core.yaml#L1062-L1118)把 AfState 定义为算法对当前状态的判断。此版本的 [getLensPosition](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L906-L913)返回内部平滑后的设定值。上层在[调用控制器之前](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/common/ipa_base.cpp#L425-L433)就把该值[存入设备状态](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/common/ipa_base.cpp#L1556-L1563)。随后 AF 在 [prepare](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L775-L829) 里产生新位置请求和报告，[VC4 送出镜头控制](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/vc4/vc4.cpp#L193-L199)，[报告再映射为公开状态](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/common/ipa_base.cpp#L1674-L1701)。以上调用顺序来自静态源码核对，无硬件到位时间记录。

为说明这个区别，单独构造[110 条曝光记录](../examples/libcamera/exposure.csv)。假设每次调用对应一张刚曝光的照片，曝光时位置等于 1 次或 3 次调用前的指令。只用过去的指令，忽略量化、加速和回差。这是人为指定的纯延迟。使用相同 `stale` 输入，从第 9 次起让目标停在 1.50 D，或每次靠近 0.025 D。相位、置信度和场景统计按表给定，未从成像物理生成。目标位置只供评分，控制器看不到。

|调用|目标|假设延迟|曝光位置 D|绝对误差 D|当次报告|
|---:|---|---:|---:|---:|---|
|9|1.50 D|1 或 3|1.00|0.50|首次 Focused|
|10|1.50 D|1|1.48|0.02|Focused|
|10|1.50 D|3|1.00|0.50|Focused|
|29|停在 1.50 D|1 或 3|1.48|0.02|Focused|
|29|已到 2.00 D|1 或 3|1.48|0.52|Focused|

同样的报告可以伴随不同误差。反过来，`zero` 假设目标与曝光位置都在 1.00 D，误差为零时仍报告 Scanning。表里的 D 值不能直接换算成照片是否清楚，还缺镜头、光圈和实际曝光时刻等信息。

### 触发式 Auto 还会延后报告

`auto_tail` 在第 6 次送入零相位，内部已经判为 Focused，外部仍报 Scanning。随后 5 次送入 −32，指令竟一直停在 1 D，直到第 11 次退出反馈才对外报告 Focused。

这里要注意[尾段乘数](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.cpp#L448-L459)的实际计算类型。[分母](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.h#L102-L104)和[剩余计数](https://github.com/raspberrypi/libcamera/blob/9fe1678b8ad5fbae875942b55b58ade23014194c/src/ipa/rpi/controller/rpi/af.h#L175-L179)均是无符号整数。小相位提前缩短预算后，接下来的分子为 4、3、2、1、0，分别除以 5 得到的整数都为零。剩余次数已经为零时还要再处理一次可靠输入才退出。`auto_interrupt` 在中间插入 5 次低置信度，尚未触发搜索，最终报告延至第 16 次。这里只记录这一提交的行为，无法推断作者意图。

## 证据和复算边界

- [固定清单](../examples/libcamera/sources.csv)列出同一提交的九份文件、Git 对象摘要和 SHA-256。下载后核对了提交树的对象摘要。清单含控制接口和完整参数文件的散列。公开目录不含第三方代码、原调参文件或二进制。
- 私有核验保留 `af.cpp` 第 267–322、331–366、433–822、840–849、922–940 行的原函数体，用对应头文件的类型和字段搭建最小对象，直接填入该版参数。以 MinGW-w64 GCC 8.1.0、C++17 禁用浮点收缩，在 O0 和 O2 下分别运行，逐行输出相同。用内存对象替代元数据、统计网格、日志和两点线性映射，直接注入上一轮对比度与 RGB，跳过传感器解析、配置加载、图像统计、驱动和调度。记录的 D 为映射前指令，未测试电机码值。完整驱动的启动、跳帧路径可能不同。
- [输入段表](../examples/libcamera/cases.csv)每行重复 count 次。每组新建未初始化的控制器，设速度、模式，Auto 另发一次触发。初始 5 次也显式列入。只有中央区域前 cells 格非空，其他格为零。cell_conf 为 −1 表示没有网格。绿色和蓝色统计固定为 100。温度、光照与场景没有物理标定。
- [上游隔离输出](../examples/libcamera/upstream.csv)中的 same 是相邻同号次数，low 是连续低置信度次数，change 是从最近检测到的变化起算的次数，steps 是剩余计数。scan、internal、reported 分别对应搜索阶段、内部判断和向上层交出的状态。before_D 是上次设定值，初次为空，command_D 是本次新设定值。数值保留小数点后 9 位。
- [独立 Python 计算](../afnight/libcamera.py)只覆盖表内模式、范围、均匀有效格和首次离开相位反馈之前的路径，包含离开当次。输入为查看源码后构造的边界用例。475 次调用并非独立试验，也没有估计真实命中率。[测试](../tests/test_libcamera.py)还核对了输入截短后的公共前缀、场景变化门槛、置信度范围和曝光取值时序。

在 night-lab 目录运行，仅需 Python 标准库。第一条复算并比较两份表，不编译或下载上游代码。

~~~powershell
python -B -m afnight.libcamera
python -B -m unittest discover -s tests -p test_libcamera.py -v
~~~

可在第一条后加 `--out ../private/night/libcamera/replay` 输出到新目录。若手头已有这一提交且文件保留 LF 换行，加 `--source ../libcamera` 指向上游源码根目录，可额外校验九个文件及关键参数。
