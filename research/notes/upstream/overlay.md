# Exiv2 与 NFView 投稿前复核

> [研究记录索引](../README.md) · 本文记录 2026-12-13 的核查结果和拟议问题。涉及版本、讨论和反馈渠道的说法均以核查当日为准。另见 [Exiv2 新旧实现的实跑对照](../../../补充研究/Exiv2-9547/README.md)与 [NFView 画布尺寸核验](../../../补充研究/NFView-size/README.md)。

2026-12-13。此轮核查只读公开文档、源码和 GitHub 记录，并按已有测试输入重算字节与表格。此阶段未运行上游程序。

|现有草稿|判断|建议|
|---|---|---|
|[Exiv2 0402](../../../night-lab/examples/afcompat/request.md)|0.28.9 的只读观察仍有效。已有开放的 [PR #9547](https://github.com/Exiv2/exiv2/pull/9547) 实现坐标和状态，尚未进入所查主线。按机型给位图命名明确留在该 PR 之外。|不要照发原需求。优先询问是否接受补充的 80 字节测试和原始位图访问用例。点名可另询后续需求。|
|[NFView Swipe Compare](../../../night-lab/examples/overlay-audit/upstream.md)|稳定加载后，主线绘图逻辑可推出当前图 B 的框跨越 A 侧。Beta 4 源码也有类似绘制顺序，但原两份位图会先被它的解析器挡掉。设计意图待确认。|先问是否有意把 B 的框作为两侧共同参照。首次只给两个归一化矩形和视口条件，勿称发布包已复现。|

## Exiv2 需要把版本和补充价值分开

- [公开发行 v0.28.9](https://github.com/Exiv2/exiv2/releases/tag/v0.28.9) 发布于 2026-08-30。既有[基线](../../../night-lab/docs/afcompat.md)用该版 Windows x64 调用命令行，26 份 0402 文件均保留完整 80 字节。计数含一对同次曝光 RAW/JPEG。核过[该版选择表](https://github.com/Exiv2/exiv2/blob/v0.28.9/src/makernote_int.cpp#L912-L913)及主线 `1d660e99` 的[版本选择](https://github.com/Exiv2/exiv2/blob/1d660e9912ec114fe34d77ba0937f91e522aaf3f/src/makernote_int.cpp#L904-L910)与[字段数组](https://github.com/Exiv2/exiv2/blob/1d660e9912ec114fe34d77ba0937f91e522aaf3f/src/tiffimage_int.cpp#L356-L415)，此路径仍只列 0100、0101。主线没有在本次编译实跑。
- [#9547](https://github.com/Exiv2/exiv2/pull/9547) 查询时为 open，目标 main，未合并。PR 分支的头提交 `51d04e3a` 在[选择器](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/src/makernote_int.cpp#L906-L912)加入 0300/0301、0400/0401/0402。按[04xx 布局](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/src/tiffimage_int.cpp#L439-L469)和[字段说明](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/doc/nikon-afinfo2.md#L19-L46)，`Exif.NikonAf24` 暴露坐标可用标志、六项几何量和结果码。偏移 7 为 0 时，保留数值并要求使用者忽略无效几何，是明确的设计选择。[Z5II 参考输出](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/test/data/test_reference_files/NikonZ5II.exv.out#L116-L126)已有 0402、标志 1、结果 1 的实测来源示例。
- [当前 PR 生成测试](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/tests/bugfixes/github/test_nikon_afinfo2.py#L21-L94)对 04xx 分配 84 字节，几何用例的标志和结果都设 1，外层只写厂牌和 Exif 入口。适合补充 80 字节、标志 0 的位图及结果翻转，不宜声称已有测试失败或所有上游测试都没覆盖这些情形。PR 说明保存未知字节，是否另有便捷接口读出位图还应请作者确认。[写回测试](https://github.com/Exiv2/exiv2/blob/51d04e3ab33690ae6b04589a5a5f3df2e6164e9c/tests/bugfixes/github/test_nikon_afinfo2.py#L129-L142)是另一项证据。本地没有测试写回。公开审阅已提过[旧模式表](https://github.com/Exiv2/exiv2/pull/9547#discussion_r4672048909)和[四字节内联测试](https://github.com/Exiv2/exiv2/pull/9547#discussion_r4672048970)，作者均有回应，不要把这两点当成新增发现。
- [本地核对器](../../../night-lab/afnight/afcompat.py)的 `check()` 用旧分组前缀 `Exif.NikonAf2.` 计数，还要求原块单独存在。它不统计 `NikonAf24.`。新版若改成子字段，旧断言可能中止，即便计数仍是零也不能排除新增组。需直接核对完整组名及原始数字。不能把基线中止报成回归。

### 可以只交三段合成值

三个不同的 80 字节块、四个用例。除下列位置外全部置零。偏移从 0 起，Nikon Type 3 MakerNote 内部 TIFF 小端，标签 0x00b7、UNDEFINED、长度 80。每块开头四字节为 ASCII `0402`，偏移 4、5 的十进制值分别为 2、207。厂牌用 `NIKON CORPORATION`，型号写入外层 IFD0 的 Model。可直接提供清单和预期结果，由上游复用其 EXV 生成器。该生成器需另加 Model 才能检验跨机身点名。

|测试|另外写入的值|预期与边界|
|---|---|---|
|坐标两例，均为 `NIKON Z50_2`|偏移 7 为 1，从 62 起顺写 6 个小端无符号 16 位数 5568、3712、2661、1597、168、218，偏移 74 分别为 0、1|各自的六个数相同，结果码不同。0 是合成反例，不能声称已有实拍失败真值。|
|同一位图，两例仅改 Model 为 `NIKON Z5_2` 与 `NIKON Z50_2`|偏移 7 为 0，12 为十进制 64，74 为 1。62–73 全为 0|从 10 起低位优先，唯一置位索引 22。两例都没有有效矩形。ExifTool 13.68 按 23 列读 A23、按 21 列读 B2。点名只用于说明后续需求，不作为 #9547 的验收条件。|

本次按上表独立构造并计算块 SHA-256。坐标 0 为 `9d0047caa7f285311a63a505abfd6975c818829f8c32d80d2a07d38adbf930c5`，坐标 1 为 `e1c8f6f5327fcf3a202f074c09522e88c4013b4095b019a48324144150bd7e3c`，两机同块为 `07784838ea5aad53ce4c42222c117512251fbbf49dcfc66b571cfe8abc42d53f`。既有[合成表](../../../night-lab/examples/afcompat/synthetic.csv)对应 `Z50_2_x207_0.jpg`、`Z50_2_x207_1.jpg` 和两条 `twin`。[实拍表](../../../night-lab/examples/afcompat/real.csv)的九份 Z50II 都是直接坐标。7762 的中心为 (2789,1868)，框为 280×280，勿与合成值混写。首次无需发 545 例、照片、原片链接、完整元数据或整个压缩包。

### 反馈和查重

[官方 README](https://github.com/Exiv2/exiv2/blob/1d660e9912ec114fe34d77ba0937f91e522aaf3f/README.md#L860-L866)将新需求、支持和缺陷引向 GitHub Issues，[贡献规则](https://github.com/Exiv2/exiv2/blob/1d660e9912ec114fe34d77ba0937f91e522aaf3f/CONTRIBUTING.md#L146-L149)要求报错前查重。已有实现的增量证据可优先在 #9547 询问。若维护者希望单开位图需求，按[功能请求模板](https://github.com/Exiv2/exiv2/blob/1d660e9912ec114fe34d77ba0937f91e522aaf3f/.github/ISSUE_TEMPLATE/feature_request.md#L10-L25)说明使用场景、期望行为、现有替代 ExifTool、真实系统及版本、工具版本与来源、调用方和测试例。不得猜填 Windows 版本或声称测试过 PR。

查询 GitHub 公开工单与 PR 的标题、正文、评论，不限开闭状态。[AFInfo2](https://github.com/Exiv2/exiv2/issues?q=repo%3AExiv2%2Fexiv2%20in%3Atitle%2Cbody%2Ccomments%20AFInfo2) 有 12 条，[0402 加 Nikon](https://github.com/Exiv2/exiv2/issues?q=repo%3AExiv2%2Fexiv2%20in%3Atitle%2Cbody%2Ccomments%20%220402%22%20Nikon)、[NikonAf24](https://github.com/Exiv2/exiv2/issues?q=repo%3AExiv2%2Fexiv2%20in%3Atitle%2Cbody%2Ccomments%20%22NikonAf24%22) 均命中 #9547。还查了 AFPointsUsed、AF bitmap、型号有无空格或下划线等写法。[#646](https://github.com/Exiv2/exiv2/issues/646) 与 [#900](https://github.com/Exiv2/exiv2/pull/900) 涉及较早的 D850 路径，[#2838](https://github.com/Exiv2/exiv2/pull/2838) 涉及区域模式文字，[#3166](https://github.com/Exiv2/exiv2/issues/3166) 涉及视频元数据。不能据此排除其他点名需求。

## NFView 两条显示路径要分别说

[主线 332209d8](https://github.com/harrymings/NFView/commit/332209d8bdc03e64fa86305ed67d57761ce2e012) 与[原复核](../../../night-lab/docs/overlay-audit.md)相同。[固定 A 且切换 B](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/App.tsx#L175-L188) 后，详情按[当前选择键](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/hooks/useStudioState.ts#L77-L110)加载。[视口](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/App.tsx#L312-L346)只接收一套详情。[左侧 A 图被裁切，后画的 SVG 取该详情的全部 AF 框](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L678-L752)。[A、B 文件名标签](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L783-L800)说明底图身份，没有说明 AF 层归属。这里假设两图及当前详情均已加载。

[发布页](https://github.com/harrymings/NFView/releases)可见最近的预发布为 [v0.1.0-beta.4](https://github.com/harrymings/NFView/releases/tag/v0.1.0-beta.4)，时间为 2026-11-21。对应提交 `e2c24ee3` 的 Tk 路径也会[固定 A 并选择新图](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/ui/viewer.py#L47-L60)，[读取当前图的框](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/ui/viewer.py#L90-L102)，[接收预览](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/ui/lifecycle.py#L89-L96)后[用 A 替换左侧像素，再画框](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/ui/viewer.py#L207-L232)。[画框循环](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/ui/viewer.py#L310-L321)没有按分界裁掉当前框。该路径与 React 的位置和按钮规则不能互套。

**不要让维护者用 Beta 4 加 7744/7740 验证主线的 39 框。** 本次按[已有数值夹具](../../../af-lab/examples/z5/fixtures.json)逐个核对 80 字节散列。两例偏移 7 为 0，62–73 全零。[Beta 4 解析](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/metadata.py#L28-L48)读到这组值会因宽高为零直接返回空框，尚未进入位图路径。[主线更改](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L351-L376)能用机型尺寸补齐。[更新日志](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/CHANGELOG.md#L46-L61)提过位图和刷新修复，不能据此认定比较时框归属已经修复。均为源码判断，未检查可执行文件。

### 最小无照片输入

1. 只测主线视口，使用两个颜色不同的纯色占位面，键 A、B，尺寸均为 4032×4032。对各自详情预置一个归一化框，按左、上、右、下给出 A = [0.20,0.10,0.30,0.20]，B = [0.20,0.60,0.30,0.70]。这是建议的组件输入，不要求用户把矩形清单导入软件。
2. 视口 1600×1172 CSS 像素，侧栏关闭，胶片条显示，适合窗口、平移为零。打开 AF，关闭其余辅助层，固定 A、选择 B，等待两图与 B 详情稳定。[尺寸公式](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L162-L182)给出图像左上 (296,76)，边长 1008。两个框的横范围同为 497.6–598.4。A 框纵范围 176.8–277.6，B 框为 680.8–781.6。
3. [分界](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L474-L477)依次取 3%、50%、97%，横位置 48、800、1552。当前逻辑预测始终画下框，后两次下框已落在 A 底图上。交换 A/B 应改画上框。同图自比不能验证框的归属。这个例子不依赖真实 AF 格距或照片内容。
4. 若需第二层证据，可仅列[坐标表](../../../night-lab/examples/overlay-audit/layers.csv)与[分界汇总](../../../night-lab/examples/overlay-audit/swipe.csv)的相关行。本次独立重数，7744 作 A、7740 作 B 时，50% 得左 12、跨线 6、右 21，M10/M11 只在 B 中出现，97% 时 B 的 39 框全落在 A 上。交换后 50% 为 12、6、17，左侧独有点改为 G10/G11。此处统计矩形路径，不代表看过软件截图。

首问可用 “In Swipe Compare, should the current photo B supply the AF rectangles even over the reference A? If so, could the UI label the AF source?” 若设计上是固定参照，建议标注来源。若希望两图各显示自身的框，再讨论两套详情及各自裁切。保持与方向、点距、切图瞬间刷新分开。

### 反馈和查重

[主线帮助](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/README.md#L143-L147)引向[使用指南](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/REVIEW_GUIDE.md#L17-L23)、应用帮助及作者 GitHub。未指定必须走哪个投稿渠道。[Beta 4 帮助](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/README.md#L85-L87)要求提供 Windows 版本、显示缩放、文件类型和步骤，并避免上传私人照片和审片设置。若只做源码询问，说明未运行、无实测 Windows 显示缩放。仓库开放 [Issues](https://github.com/harrymings/NFView/issues)，可作候选渠道。查询时 [所有状态的公开工单及 PR](https://api.github.com/repos/harrymings/NFView/issues?state=all&per_page=100)和[所有状态的 PR](https://api.github.com/repos/harrymings/NFView/pulls?state=all&per_page=100)均返回空数组。未见明确说明跨界框归属的公开反馈。不能排除私下讨论、已移除内容、其他分支或不同表述。发出前应复核两项目当时的版本、PR 状态和新增讨论。
