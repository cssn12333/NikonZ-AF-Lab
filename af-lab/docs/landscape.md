# 尼康 Z 照片自动对焦的公开研究

检索于 2026-12-13。资料包括开源项目、公开方法、限制许可项目及尚待验证的实验。部分项目提供的是观测或单项控制能力，实际增益须查对应机型、版本、原片和对照条件。所列实机结果除特别标明外均为项目方报告。文中相对日期或省略年份的月份均指 2026 年。引用项目未随包分发。

## 1　哪些问题还能继续做

- 对焦框相同时，距离码能否解释锐度变化？[Z8 的 34 趟独立复算](z8-audit.md)和[梯度反例](metric-check.md)给出可复核的边界。
- 对焦点是否被叠加到了正确的像素位置？[Z5II 多点位图](z5-metadata.md)比较三套公式的坐标差，仍欠官方回放对照。
- 预判什么时候有用，什么时候会让主体切换更慢？[虚拟执行器](simulation.md)把相同观测送进不同策略，在曝光时刻计分。
- 原厂机身持续驱动会不会降低静止目标清晰率？[配对实验](field-guide.md)提供可在原厂设置下执行的起点。本文检索未见目标组合上可重算的成对原始结果。

## 2　开源项目对照

### 2.1　能改变照片 AF 行为或记录内部状态的项目

| 项目、版本与许可 | 已经展示的能力 | 适用边界与可贡献处 |
|---|---|---|
| [Tony-Liu217 / Z8 AF](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)，04.24，12-12，GPL-3.0 | Z8 C3.11 静态靶、鸟靶、前景干扰的逐张位置、相位估计、指令状态和框内锐度 | 已做[分组审计与按趟评价](z8-audit.md)，仍待独立评分目标区域 |
| [JKWTCN / Z7II Extensions](https://github.com/JKWTCN/z7ii-extensions/releases/tag/v0.34.0)，Z7II C1.70，12-12，MIT | [256 张 USB 回放](https://github.com/JKWTCN/z7ii-extensions/blob/main/docs/enhanced-face-detection.md)中，至少一眼正确 194→197，双眼正确 171→180。[遮挡辅助](https://github.com/JKWTCN/z7ii-extensions/blob/main/extensions/plugins/tracking_reacquire/reacquire.c)用最近可靠位置引导原厂匹配，[默认关闭、保留 400 ms](https://github.com/JKWTCN/z7ii-extensions/blob/main/docs/focus-improvements.md) | 最贴近“遮挡后回不来”。[鸟类 AF](https://github.com/JKWTCN/z7ii-extensions/blob/main/docs/bird-af.md#L60-L66)提交的候选画面年龄中位数 365→101 ms，但恢复区域到首框 229→571 ms。应同时看首次捕获和连续跟随。尚缺同场照片清晰率 |
| [WonderLantern / Z30](https://github.com/WonderLantern/wonder-lantern-z30/releases/tag/v0.8.0)，C1.20，12-12 主线，原创部分 MIT，[部分另有条款](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/THIRD_PARTY_NOTICES.md) | [交接回放](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/research/af/replay_handover.py)、[AF-C 增强](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/af-tracker.md#L437-L483)、[镜头限焦实机](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/lens-focus-lock.md#L238-L252)。失跟时交回普通 AF-C，限制部分镜头搜索范围 | v93 有实机反馈，后续改动需分别核对。回放需特定日志，公开树未见完整原始输入。[框中心跳变显著减少](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/af-tracking-research.md#L897-L902)仍缺同拍成片验证 |
| [WonderLantern / Z5 一代](https://github.com/WonderLantern/wonder-lantern-z5/blob/main/docs/WIDE_AREA_AF.md)，C1.50，12-07，MIT | B65 宽区域内选主体、跨帧保留 ID、候选送入原厂对焦。作者实机核过人物与动物，眼子框偏移另待核 | 有价值的区域选择先例。Z5II 机型和处理器代际不同 |
| [JevenShaw / Z6 一代](https://github.com/JevenShaw/nikon-z6-custom-wide-af)，C3.80，12-11，MIT | 宽区 L 启用人物/动物识别，可调区域大小。作者列实机和离线验证 | 可研究缩小区域能否减轻背景吸附，缺逐张命中率 |
| [Z7 一代](https://github.com/tylermcm/nikon-z7-extensions/blob/main/notes/SUBJECT_TRACKING.md)，C3.80，12-10，多来源许可。[Z fc](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc)，C1.81，v2.7，12-10，按上游条款 | Z7 自动区域 AF-C 调用原厂跟踪，专题列离线及仿真检查。Z fc 有 Z30 跟踪及限焦移植 | 前者相应实机验证待补。代码可移植与同镜头增益可复现要分开 |
| [South-Bridge / Z8 单点识别](https://github.com/South-Bridge/z8-single-point-subject-detection)，C3.11，v35/v36-lite，12-05，GPL-3.0，另见 [NOTICE](https://github.com/South-Bridge/z8-single-point-subject-detection/blob/main/NOTICE) | [实机记录](https://github.com/South-Bridge/z8-single-point-subject-detection/blob/main/docs/04-test-record.md)有单点模式请求主体检测、双框共存、设置持久化。[动态区域](https://github.com/South-Bridge/z8-single-point-subject-detection/blob/main/docs/06-dynamic-area.md)为分开的实验模块 | 候选与双框能工作。指定点与识别目标深度不一致时，实际对在哪里仍须实拍 |
| [XinmiaoZhao / NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.5.1)，Z8 C3.11，11-23，GPL-3.0-only | [验证清单](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/main/docs/validation.md#L9-L17)涉及录像触控 AF 卡顿及裁切照片对焦框坐标 | 直接价值在显示、交互和裁切。[合并模型请求 #99](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/99)单独看，未见照片追焦命中提升数据 |
| [RdWing / z63patch](https://github.com/RdWing/z63patch/releases/tag/v0.2.1-c201)，Z6III C2.01，12-08，主线 AGPL-3.0-only，部分 GPL-3.0-only | 发布时以仿真为主，后续主线记载实机启动。已有[开放画幅 AF 坐标适配](https://github.com/RdWing/z63patch/blob/main/native/arm_time/groups/open_gate_af.c#L14-L16) | [README 研究项](https://github.com/RdWing/z63patch/blob/main/README.md#L122-L139)中眼部、追焦和 Z5II 支持还应按计划看待 |
| [He0xD4C0 / Nikon_Z5_2](https://github.com/He0xD4C0/Nikon_Z5_2-firmware-research)，C1.20，10-31，MIT。[Fenestra #5](https://github.com/WonderLantern/Fenestra/issues/5) | 有 Z5II 实机勘察、固件格式研究和离线模块加载实验 | 未见可直接观测照片 AF、闭环追焦或测定成片收益的 Z5II 实现。[官方 C1.20](https://downloadcenter.nikonimglib.com/zh-cn/products/648/Z5II.html)是公开发行版本，实装待核 |

### 2.2　EXPEED 7 主体检测与仿真

| 项目、活动与许可 | 做到哪一层 | 不能由此推出什么 |
|---|---|---|
| [WonderLantern / e7-bird-network](https://github.com/WonderLantern/e7-bird-network)，10-25，[许可说明](https://github.com/WonderLantern/e7-bird-network/blob/main/NOTICE.txt) | [验收边界](https://github.com/WonderLantern/e7-bird-network/blob/main/docs/01_SCOPE_AND_ACCEPTANCE.txt)为 ZR C1.10 鸟类网络的 Windows CPU 复现。作者报告两种可公开合成输入与硬件输出逐位对齐，另六项图片未公开 | 范围不含 ISP、跨帧跟踪和调焦。不能把所有模型看成可自由分发的开源权重 |
| [aoyukkk / forest-bird-af](https://github.com/aoyukkk/forest-bird-af/tree/main/benchmark/1000)，12-11，代码 Apache-2.0，自制文档和元数据 CC BY 4.0 | Z8 C3.11 鸟类网络，困难和普通各 500 张。鸟、头、眼分层计分并罚背景误框。普通组只给标注、哈希和原预测，困难组有公开输入 | composite-af-v3 是单帧几何选择分。可以扩展到跨帧身份和遮挡，须另测实际焦平面 |
| [YCX81 / expeed7-models](https://github.com/YCX81/expeed7-models)，12-11，[measurement](https://github.com/YCX81/expeed7-models/tree/main/measurement) 为 AGPL-3.0-only，其余单查 | [评测 JSON](https://github.com/YCX81/expeed7-models/blob/main/benchmarks/ipu_pcnnp_benchmark.json)中人物难例 mAP 0.1278→0.1540，干净样本 0.2884→0.2887。[主机阈值模拟](https://github.com/YCX81/expeed7-models/blob/main/measurement/host.py)参考 Z6III C2.01 | 这组指标看身体、脸和头，不能解读成人眼合焦率。模型实际部署、推理、跟踪和镜头控制须逐层验证 |
| [QHXWL / zf-afmodels](https://github.com/QHXWL/zf-afmodels)，Zf C3.01，12-12，CC BY-NC-SA 4.0 加例外 | [第一轮实机记录](https://github.com/QHXWL/zf-afmodels/tree/main/benchmarks/2026-12-12-hw-first-run)报告七组权重驻留，后续修自动模式卡死问题 | 仅能验证写入和驻留的部分环节，不能假定处理器每次采用新权重或合焦率有增益 |
| [WonderLantern / z63-qemu](https://github.com/WonderLantern/z63-qemu/blob/main/README.md#L48-L84)，11-29，按文件许可 | Z6III 合成 Bayer 取景、电子快门 JPEG、[合成镜头应答](https://github.com/WonderLantern/z63-qemu/blob/main/patches/0057-Z-6III-a-synthetic-lens-on-the-mount-the-EXPEED-s-le.patch#L49-L60) | 可以查事件与界面。不能用通用应答推导实际镜组运动、回差和曝光误差 |
| [z8-qemu](https://github.com/WonderLantern/z8-qemu) 11-08、[z9-qemu](https://github.com/WonderLantern/z9-qemu) 10-23、[zf-qemu](https://github.com/WonderLantern/zf-qemu/blob/main/qemu/hw/arm/nikon-zf-lens-profile.h#L55-L66) 11-02、[z5-qemu](https://github.com/WonderLantern/z5-qemu) 12-01，主要 GPL-2.0-or-later | Z8 能模拟采集保存，[YCX81 分支](https://github.com/YCX81/z8-qemu)有动态 Bayer 输入和虚拟镜头，见上游 [PR 18](https://github.com/WonderLantern/z8-qemu/pull/18)。Z9 明列 AF/PDAF 在范围外，Zf 镜头资料不含电机，Z5 是一代 | 注入视频或照片后能显示取景，离“镜头移一步，下次相位观测随之变化”还有关键一段。未见对本套器材验证的闭环 |
| [WonderLantern / Fenestra](https://github.com/WonderLantern/Fenestra) 12-05、[YCX81 / fenestra-z8](https://github.com/YCX81/fenestra-z8) 12-08，CC BY-NC-SA 4.0 系，细看各仓例外 | 前者主要 Z9/ZR，后者 Z8 C3.11 有实机取景、叠加处理耗时和拍摄事件记录，报告部分组合增加取景负载 | 可借鉴测量工具自身扰动。取景掉帧不直接等于 AF 运算掉帧 |

### 2.3　镜头控制和软件仿真

| 项目、时间与许可 | 已有实现或数据 | 最值得复用的部分 |
|---|---|---|
| [Techart TZM-02 v2.1.2](https://github.com/lxlde1988/Z-mount-impl-on-Techart-TZM02/releases/tag/v2.1.2)，12-02，MIT | 作者用 Zf 与 Helios-44 58/2 报告照片 AF-C 人眼可用。机身定目标，转接环电机推动整支手动镜头。[伺服](https://github.com/lxlde1988/Z-mount-impl-on-Techart-TZM02/blob/v2.1.2/src/servo.c#L350-L525)、[惯性摩擦噪声模拟](https://github.com/lxlde1988/Z-mount-impl-on-Techart-TZM02/blob/v2.1.2/tools/hosttest/sim_motor.c)、[换向等回归](https://github.com/lxlde1988/Z-mount-impl-on-Techart-TZM02/blob/v2.1.2/tools/hosttest/test_servo.c#L270-L418)均可看 | 适合补“曝光发生在运动中途时误差多大”。[模拟时钟](https://github.com/lxlde1988/Z-mount-impl-on-Techart-TZM02/blob/v2.1.2/tools/hosttest/sim_motor.c#L94-L112)每读一次会前进，新增记录应复用原时刻，并核对开关记录前后轨迹一致。电机参数不能移给原生 STM |
| [Konamill-bot / x2d-pdaf-sim](https://github.com/Konamill-bot/x2d-pdaf-sim)，12-04，MIT | [Python 与 C99 闭环](https://github.com/Konamill-bot/x2d-pdaf-sim/tree/main/af_c)，含相位、置信度、多区、预测、遮挡、急停与反向。[渲染实验](https://github.com/Konamill-bot/x2d-pdaf-sim/tree/main/out/rendered-subjects)有 384 组配对片段、4 策略、共 110,592 次模拟曝光，按指定主体几何弥散圆直径不超过两像素评分 | 它已经做了按曝光打分。该实验用 30 Hz、每周期最多 0.18 mm 的简化执行器，[具体更新](https://github.com/Konamill-bot/x2d-pdaf-sim/blob/main/scripts/run_rendered_subjects.py#L124-L173)。可补异步曝光、方向相关时延与按实拍留出验证。[作者声明](https://github.com/Konamill-bot/x2d-pdaf-sim/blob/main/DISCLAIMER.md)说明参数为假设 |
| [Raspberry Pi / libcamera AF](https://github.com/raspberrypi/libcamera/blob/main/src/ipa/rpi/controller/rpi/af.cpp#L433-L470)，11-12 主线，该文件 BSD-2-Clause | 公开连续相位控制、微小误差抑制、置信度和移动限速，可参照代码理解如何减少微调 | 可把误差抑制与预测作为两个独立变量，在相同噪声和轨迹上比较。与尼康机内算法无直接对应 |
| [anvcor / lens-bench](https://github.com/anvcor/lens-bench/blob/main/js/app.js#L2713-L2734)，12-12，GPL-3.0 | 用光学处方和物距插值求合焦、分析像差 | 能解释焦移与光学敏感性。未确认有三支具体镜头的匹配处方，不能提供马达响应 |
| [NijiN.converters](https://github.com/A2Sumie/NijiN.converters/releases/tag/v2.25R2) 12-03、[Megadap ETZ21 Pro Plus](https://github.com/whc1223/megadap-ETZ21pro-plus-lib) 12-02 | 两者均是 E 转 Z 方向的公开线索。前者报告 Z8 配适马的通信计数，后者列微颤、焦移补偿等改动 | 所查发布内容以成品、说明为主，未见可按开源许可复查的完整控制源码。通信零丢包也不能代替连续合焦率 |

### 2.4　不改机身就能用的工具

| 项目、版本与许可 | 读到或能操作什么 | 在本研究中的用法 |
|---|---|---|
| [ExifTool 13.68](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L4923-L5070)，12-10，Perl 同许可 | 明列 Z5_2 的 0402。坐标有效时读框，无坐标时在适用的自动区域或 3D 模式读点阵。FocusResult 记录最近 AF 操作的判定。[LensData](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5918-L5954)里距离及位置码有 LensID 条件 | 首选批量读取。实测副厂镜头时要保留空值、镜头原名和版本，不能把空值当无限远或对焦成功 |
| [Focus Points v3.6](https://github.com/FocusPointsLrC/Focus-Points/releases/tag/v3.6)，12-09，Apache-2.0 | [#286](https://github.com/FocusPointsLrC/Focus-Points/issues/286) 已涉及 Z5II 支持。[#444](https://github.com/FocusPointsLrC/Focus-Points/issues/444)取消特殊强调 PrimaryAFPoint，因为启用点可能与最终选点不同 | 已用 Lightroom Classic 时适合核图。不能单凭标记还原整个眼睛识别与追焦过程 |
| [NFView](https://github.com/harrymings/NFView)，12-12，MIT | Windows 本地看 NEF，提供 AF 框、放大比较、峰值。[解析](https://github.com/harrymings/NFView/blob/main/nfview/metadata.py#L310-L387)区分 0402 框和点阵，[单测](https://github.com/harrymings/NFView/blob/main/tests/test_core.py#L166-L219)覆盖 Z5II 单点、点阵与 DX | 适合初筛和盲评后揭示对焦框。现有 Z5II 单测用构造数据，可补真实脱敏样本 |
| [digiKam 9.2.0](https://www.digikam.org/news/2026-11-29-9.2.0_release_announcement/)，11-29，GPL-2.0-or-later | [#511622](https://bugs.kde.org/show_bug.cgi?id=511622) 有 Z5II 机主 NEF/JPEG 反馈。该单已关闭，维护者曾希望见到极边缘多点与相机回放照片 | 适合 Windows 无需订阅的交叉核对。可[对照三种公式的坐标差异](z5-metadata.md) |
| [Exiv2 v0.28.9](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9)，08-30，GPL-2.0-or-later | [MakerNote 分派](https://github.com/Exiv2/exiv2/blob/v0.28.9/src/makernote_int.cpp#L912-L924)中 0x00b7 列 0100/0101，所查[主线](https://github.com/Exiv2/exiv2/blob/main/src/makernote_int.cpp#L906-L918)同一处未见 0402 | 可提交最小回归输入、期望字段、与 ExifTool 的对照。先核对当前工具输出，不把老网站文本当新版错误 |
| [Anicrop Studio 7.0.0 beta](https://github.com/R4ksh4/AnicropStudio/releases/tag/v7.0.0-beta)，12-05 主线，Apache-2.0 | [Nikon 解析代码](https://github.com/R4ksh4/AnicropStudio/blob/66d9f8e3f70cb7daf02d2c9f3035a273605cba80/nikon_af.py#L36-L90)专门匹配 0400/0401，其他情况尝试扫描，找到几何框就返回 in_focus=True | 可补 0402、有框但判失焦、无框有点阵三类测试。这个返回值不适合直接算机身合焦率 |
| [SuperPicky](https://github.com/jamesphotography/SuperPicky)，12-12。[Burst Ranker](https://github.com/talonfab/burst-sharpness)，08-29，MIT | 前者按鸟头清晰度、美学等作批内排序，其 [LICENSE](https://github.com/jamesphotography/SuperPicky/blob/master/LICENSE) 标为 AGPL-3.0，与 README 的 GPL-3.0 说法不一致。后者可读 NEF 内嵌图，按拉普拉斯方差排序 | 可借鉴连拍分组和人工复核。整组全糊也会有第一名。排序与达到固定清晰门槛是两种问题 |
| [AutofocusTester](https://github.com/horshack-dpreview/AutofocusTester/blob/main/focustest.sh#L110-L213) 与 [ZFocusShift](https://github.com/horshack-dpreview/ZFocusShift/blob/main/zfocusshift.sh)，2023-12，GPL-3.0 | 前者用 gPhoto2、ExifTool、MTF Mapper 做近远重置、两块靶的清晰度与位置码统计。后者用相对步进与位置码做焦点包围 | 有现成静态重复性先例。脚本依赖 Bash 和特定裁切坐标，不能直接当作 Z5II 的 Windows 连拍工具 |
| [MTF Mapper](https://sourceforge.net/projects/mtfmapper/)，[Windows 0.7.40](https://sourceforge.net/projects/mtfmapper/files/windows/)，2024-11-27，BSD | 量化斜边清晰度，配套专用靶可估最佳焦点偏移 | 可做光学对照。自制平面靶适合目视比细线，不能直接当它的专用标定靶 |

### 2.5　联机控制与实时观察

| 项目与许可 | 证据 | 使用限制 |
|---|---|---|
| [libgphoto2](https://github.com/gphoto/libgphoto2)，2.5.34，05-30，LGPL-2.1 | [Z5II 实机邮件](https://mail-archive.com/gphoto-devel@lists.sourceforge.net/msg01233.html)记录 USB 0456、NEF 拍摄和调焦能力枚举。[命令实现](https://github.com/gphoto/libgphoto2/blob/29e59e2d03620cb65da0ebde4ea4113a697757ca/camlibs/ptp2/config.c#L8983-L9144)含对焦、选点、手动驱动 | 读到支持列表不保证每个组合可用。[明确机型表](https://github.com/gphoto/libgphoto2/blob/29e59e2d03620cb65da0ebde4ea4113a697757ca/camlibs/ptp2/library.c#L1829-L1848)与通用 PTP 探测分开看 |
| [NICO v1.0.5](https://github.com/haecksenwerk/nico)，12-08，MIT | Android USB，作者测过 Z5II。[取景实现](https://github.com/haecksenwerk/nico/blob/v1.0.5/app/src/main/java/com/haecksenwerk/nico/ptp/PtpSession.kt#L485-L518)记录 384 字节头与 6048×4032 坐标系。当前主要输出图像与坐标系尺寸 | [状态灯](https://github.com/haecksenwerk/nico/blob/v1.0.5/app/src/main/java/com/haecksenwerk/nico/camera/CameraRepository.kt#L259-L298)涉及设备就绪推断，无法验证眼睛锐度 |
| [OpenZCine](https://github.com/erik-sutton95/OpenZCine#supported-cameras) / [OpenCine](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/PTPLiveViewObject.swift#L617-L682)，12-12 主线，Apache-2.0 | 前者列出 Z5II 监看/控制。后者从扩展预览头解析 AF 驱动、跟踪、框与脸眼信息，依据包含 ZR 原帧及[构造测试](https://github.com/erik-sutton95/OpenZCine/blob/main/Tests/OpenZCineCoreTests/LiveViewFrameTests.swift#L117-L183) | 预览头有多种格式，不与 NICO 直接套偏移。可贡献 Z5II 分模式实测、连拍有无中断、预览与曝光可否配对 |
| [帧澈 ZENCHE](https://github.com/Tauber01/ZENCHE)，v1.5.15，08-22，MIT | Windows 中文界面，有[机型验收清单](https://github.com/Tauber01/ZENCHE/blob/main/docs/CAMERA_TEST_CHECKLIST.md)。[Windows 对焦动作](https://github.com/Tauber01/ZENCHE/blob/v1.5.15/native/windows/Services/PtpCamera.cs#L1300-L1370)会先尝试写设置，再请求 AF | 第一轮建议在机身上按快门，联机另做扰动对照。PTP 是电脑与机身的接口，不能当作卡口上每次电机指令的记录 |
| [尼康官方 SDK](https://sdk.nikonimaging.com/information/en/)，授权软件 | Remote Module SDK 2.0 已列 Z5II | 可作 Windows 联机备选，单独处理授权，未见能导出完整相位和电机时间序列的公开保证 |

## 3　DonkeyKane 六期视频与原始证据如何对应

抽看了六期画面与字幕，重点复听了第三期 02:10–02:32，并把关键说法与所引项目逐项对照。视频最有用的思路是把“机器认出眼睛”拆成数个可分别检验的过程。

| 视频与时段 | 可以带进研究的内容 | 需要限定的部分 |
|---|---|---|
| [第 1 期](https://www.bilibili.com/video/BV1pvCezbEHL/?t=57) 00:57–02:52 | 区分传感器、处理、通信和执行。[尼康 AF 系统](https://www.nikon.com/company/technology/technology_fields/software_and_systems/af_system/)确认 Z9 每秒 120 次 AF 计算 | Z5II 速率待测。[85/1.2 S](https://www.nikon.com/company/news/2023/0207_lens_01/) 用 STM，不能用作 SSVCM 标杆。[厂方速度口径](https://www.nikon.com/company/news/2026/0224_imaging_01/)不能当通用加速度倍率 |
| [第 2 期](https://www.bilibili.com/video/BV1fMCBzYEjt/?t=49) 00:49–02:26 | 光圈、光照和焦移都值得分别控制。查表范围也适合做边界检查 | 取景时实际工作光圈、光信号与噪声都须验证。示意图中的误差倍率不能写入 Z5II 标定表。先同 f/4，再单独评价各镜头全开 |
| [第 3 期第一层](https://www.bilibili.com/video/BV1tvC6zXETm/?t=19) 00:19–00:59 | 识别框、测距支撑区域和最后一张照片中的清晰平面可能不同。可用多深度目标或纹理方向检验 | [RawTherapee 参数](https://github.com/RawTherapee/RawTherapee/blob/dev/rtengine/camconst.json#L2111-L2132)和[频谱](https://photonstophotos.net/GeneralTopics/Sensors_%26_Raw/Sensor_Analysis_Primer/Energy_Spectra_and_Repeating_Patterns.htm)是 Z6/Z7 等证据，不能锁定 Z5II 的相位行间距或窗口。[Kasson 的 Z7 静态试验](https://blog.kasson.com/nikon-z6-7/z7-with-105-1-4-focus-shift-pinpoint-and-single-af-accuracy/)与[Z6 的取景观察](https://www.fredmiranda.com/forum/topic/1609329/1)不足以排除所有机型的所有反差微调 |
| [第 3 期第二层](https://www.bilibili.com/video/BV1tvC6zXETm/?t=59) 00:59–01:48 | [Z30 检测缓冲记录](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/subject-detect-research.md#L149-L208)确有 320×228 的灰度有效区。[HO000093](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/af-tracking-research.md#L140-L155)出现检测计数 1/0 交替，导致要求连续命中的早期交接策略失败 | 同文有其他有效尺寸。它描述检测输入，不能当相位传感器分辨率。日志采样交替也不能折算成每两张有一张脱焦 |
| [第 3 期第三层](https://www.bilibili.com/video/BV1tvC6zXETm/?t=108) 01:48–02:31 | [AF000118](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/af-tracking-research.md#L44-L57)和[AF000078](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/af-tracking-research.md#L218-L225)能支持特定 OK 追踪路径下的人脸交接问题。02:23 画面比较的是两个**黄色**主体框，[样式表](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/af-frame-colour.md#L26-L32)与此有关 | 2013 字符串本身说明不了以后改过多少。Z30 的显示逻辑不能证明 Z5II 绿框如何触发。特别值得核对 [Z5II 自定义 a10](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_focus_point_display_216.html) |
| [第 3 期结尾](https://www.bilibili.com/video/BV1tvC6zXETm/?t=151) 02:31–03:00 | EXPEED 7 已有独立鸟类检测网络的复现。可以把微点 AF 作为静态参考之一 | [Z5II 手册](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/focus_37.html)限定微点在照片 AF-S 使用，不能拿来跟拍运动。[Z8 网络基准](https://github.com/aoyukkk/forest-bird-af/blob/main/benchmark/1000/README.md)也无法替代眼睛成片测试 |
| [第 4 期](https://www.bilibili.com/video/BV1MiCJzaEqr/?t=106) 01:46–03:22 | [Z30 限焦研究](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/lens-focus-lock.md#L92-L115)中，半按期间某类驱动命令平均约 15 条/秒，另一次动作内 2–6 条、间隔约 30 ms。[TZM-02](https://github.com/lxlde1988/Z-mount-impl-on-Techart-TZM02/blob/v2.1.2/src/zmount.c#L513-L553)存在条件满足才发送的 1 ms 状态回报 | 总线时钟、状态回报、平均发令数、动作中发令间隔和镜组响应是五个量。视频后段各机身延迟条为仿真示例，不能把 15 Hz 固定为 Z5II 的追焦上限 |
| [第 5 期](https://www.bilibili.com/video/BV1iCCnz1EGh/?t=34) 00:34–02:51 | [Z6III 研究文档](https://github.com/WonderLantern/z63-qemu/blob/main/patches/0055-docs-z63-tools-the-body-MCU-s-lens-side-recovered-fr.patch#L1277-L1330)给出了连接流程表和若干块长 | 83 个表项有分支及收尾，见[模拟轨迹](https://github.com/WonderLantern/z63-qemu/blob/main/patches/0055-docs-z63-tools-the-body-MCU-s-lens-side-recovered-fr.patch#L1399-L1409)。7,426 字节的长度不能确定每个字段用途。唯卓仕 9/2.8 的个例不能解释 85/1.8 |
| [第 6 期](https://www.bilibili.com/video/BV1v2CnzCEA5/?t=62) 01:02–03:10 | 转接、区域选择、遮挡后恢复值得分别设对照。片末也明确保留未知量 | 转接环、不同镜头、处理器一次换掉多个因素。先测原生 Z 组合，不拿动画中的成功率或延迟做基线 |

**Z5II 显示。** Z5II 的 a10 开启 AF-C 完成对焦显示时，绿色表示相机作出了合焦判断。尼康在[对焦注意事项](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/focus_37.html)里也提醒，未能合焦时有时仍可能显示绿色。要研究“亲眼看见绿框，照片仍虚”，必须另有与曝光配对的屏幕记录。单份 NEF 的 FocusResult 不能重建当时显示颜色。若没有同步记录，报告名称应写“机身记录为合焦时的目标清晰率”。
