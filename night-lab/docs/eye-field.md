# 第二阶段实拍 · 绿框对着这只眼，虹膜清楚吗？

先完成[静态单点试拍](../../af-lab/docs/field-guide.md)，确认自己能分辨轻微发软，也能[把背屏录像和曝光配对](sync.md)。这轮只试单人静坐、单张拍摄。**曝光附近，手机拍到的每一帧都显示同一只眼上的对焦点为绿，照片里这只眼的虹膜还会发软吗？** 以下是待验证方案，没有真人结果。

[打开离线核对页](../examples/eye-field/index.html)　·　[只有表头的空表](../examples/eye-field/record.csv)　·　[16 次合成练习](../examples/eye-field/demo.csv)　·　[时间误差](sync-limits.md)

**不用命令行。** 双击 `examples/eye-field/index.html`，先看标成“内置合成示例”的 W 卡，发软 / 可判应为 2 / 3。点击“下载排好顺序的空表”，按字段表中的字母和数字填写，未尝试的整行移除，没拍成的尝试要保留。另存为 UTF-8 逗号分隔 CSV，再点“选择本地 CSV”。确认来源标签和当前条件，展开“逐次查原始标签”复核。页面不上传、不自动保存。

## 先认清 Z5II 的框

照片模式选 AF-C。根据[对焦与拍摄对象侦测](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/focus_37.html)，在照片拍摄菜单设「AF区域模式」和「AF/MF拍摄对象侦测选项」。主指标只用预先指定的眼，另一眼作对照。

|代号|设置与操作|怎样认点|
|---|---|---|
|S|单点 AF，关闭侦测，手动把点放在指定虹膜上|单点是位置对照，不在手册列出的自动对焦主体侦测模式内|
|A|自动区域 AF，人物，先让相机选|不能自由摆点。多人时有灰色候选，可用左右键换对象。灰框不算选中|
|W|宽区域 AF(S)，人物，宽区对准指定眼一侧|区内含另一眼也照录。只有大区域框或人脸框时，不算指定眼框|
|D|3D 跟踪，人物，起点放在指定眼，半按启动并保持到拍完|松开结束跟踪。起点不保证后续始终在同一只眼|

[自定义 a10](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_focus_point_display_216.html)的「AF-C完成对焦显示」设为 ON，绿表示机身判定合焦。[对焦注意事项](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/focus_37.html)也提醒未能合焦时仍可能显绿。OFF 的说明写红或黄，另有「3D跟踪对焦点颜色」白或红可选。**各模式中外框、眼框、跟踪点怎样叠色，以及 3D 两项的显示优先关系待实机核对。** 预演时分模式看清哪一层变色，记下 3D 设定。无法辨认就留未知。只亮起或呈黄、白、灰都不算绿。非绿也不能当作失焦。

侦测到双眼后可用 [f2「切换眼睛」](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmf_custom_controls_shooting_259.html)指定的控制。手册提醒触屏未必选中想要的眼。主试不纠正选眼。若另测人工切眼，另开一表，记录是否确实切到，不并入主试。

## 一轮只试 16 次

1. **定目标。** 只用自己或知情同意的成年人。相机和座位固定，双眼可见，视线和头部转角尽量不变。按照片正向画面的左或右指定目标，不随框改。先选定一处可辨的虹膜纹理、同眼一小段睫毛和另一眼的虹膜。用放大手动对焦分别拍参考和轻微前后偏焦练习。若纹理本来就分不开，先改距离或光线。两眼同样清楚时，景深可能掩盖选眼差异。
2. **定条件。** 只有实际拍在 f/1.4 才报 f/1.4。f/1.8 先导单独报。[拍摄光圈](aperture.md)不能直接当作对焦时的光圈。固定镜头、焦距、距离、无明显闪烁的光源、快门类型与速度、ISO 和处理方式。光线足够可从 1/1600 s 起试。缩光圈查景深时另做一轮，重拍参考，注明曝光补偿办法。照片、背屏录像、眼部裁片和对应表均留本机，关闭自动上传，不公开眼部小图。
3. **定触发。** 这轮用[单张拍摄](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/release_mode_39.html)、[a1「释放」](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_af-c_priority_selection_207.html)和 [a6「快门/AF-ON按钮」](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_af_activation_212.html)，有别于纸靶的仅 AF-ON。每次从同侧相近离焦量重新开始，半按约 1 秒，按预定节拍全按一次，别等绿才拍。每次松开再来，没拍成也占一次。四组依次为 **S A D W、A W S D、W D A S、D S W A**。每种模式在四个顺位各出现一次，只够试流程。
4. **定时序。** 关闭 [d5 曝光延迟](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmd_exposure_delay_mode_234.html)、[d12 暖色显示](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmd_warm_display_colors_241.html)和[拍后自动显示](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/pbm_picture_review_301.html)。关 d5 仍有释放、扫描和显示时差。实体号码放在画面边缘、接近眼睛高度，先确认不抢框。手机同帧直接拍到实体号码和背屏，不能读背屏回显作时钟。照片读到 k，保护段取手机所见 k−1 末帧、k 全部帧和 k+1 首帧。黑屏、停画、跳号、漏帧、换眼或混色都不能补成全绿。若每次都黑屏，只报告清晰度和无法配色，不能改用按下前最后一个绿框。

## 先看成片，再看录像和回放

同拍 NEF 和 JPEG 只算一张。统一显影和倍率，打乱顺序，隐藏框、号码和模式。每张按眼角找回同一处纹理，别用纸靶的固定裁片。

先封存评分，再逐帧看录像。屏上须能分清活动眼框，小框中心一直落在同一只眼的上下眼睑之间才记到该眼。S 看单点中心，位置模棱两可就记 U。最后可在[播放显示选项](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/pbm_playback_display_options_296.html)勾「对焦点」，在[照片信息](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/photo_information_58.html)核对拍摄所用位置。即便屏上眼睛睁开，成片也可能已瞬目，分开记录。回放点不能补当时颜色。回放与录像不一致单列，保留原判。

空表每次按键一行，不写姓名、文件名、序列号、位置或时间。固定镜头、机位和触发方式。不同光圈、a1 或指定眼可追加到同一表，页面按条件分开显示。相同条件的另一轮另存，避免重复组次。核对页只接受上述四组顺序，实际顺序不同须保留原记录另查。

|列|取值|
|---|---|
|`kind,block,slot,mode,a1,f_number,target`|实填用 real，练习用 synthetic。组和组内次序各 1–4。模式见上表。a1 释放 R、对焦 F、对焦+释放 FR。光圈写数字，目标按画面左 L 或右 R|
|`shot,sync`|1 有照片，0 未拍成，U 无法核实，后两者余列填 NA。同步 OK 表示号码与帧连续，CODE 号码不清，GAP 缺邻号或有断点。非 OK 时点和颜色均 U|
|`point,color`|保护段一直在目标眼 T、一直在另一眼 O、只有脸框 F、连续看见目标转到另一眼 TO、黑屏或停画 B，其余 U。仅 T 或 O 可记全绿 G、全程明确非绿 N，混色或不清记 U|
|`view,iris,lashes,other`|目标可评 OK，瞬目 BLINK，遮挡 HIDE，明显拖影 SMEAR，参考不足或不明 U。后三个分数依次为目标虹膜、同眼睫毛、另一眼虹膜。0 与参考相当，1 局部纹理并合，2 明显丢失，U 不可判。目标不可评时虹膜记 U，另一眼独立判|
|`replay`|回放点位于目标 T、另一眼 O、多点或其他 M、未见 N、未查或不明 U|

## 怎样报告

按模式分别列尝试数、得片数、黑屏及其他未知、另一眼与换眼次数。仅在同步 OK、点 T、颜色 G 的照片中，另报可判虹膜数和其中 1 或 2 的张数。用同样方法另列 N，分母为零写不可估。S 单列。不要把另一眼更清楚倒推成换眼，只有连续看见换眼才记 TO。睫毛清晰而虹膜软值得复试，不能据此断言焦平面向前偏。

[合成表](../examples/eye-field/demo.csv)的 W 有 4 次目标眼附近全绿，1 张成片瞬目，3 张可判中 2 张虹膜发软而睫毛清楚。其中 1 张回放指向另一眼。另列回放也指向目标时为 1/2。A 的第 1 组虽然是绿且目标虹膜明显软，框却在另一眼，不进这个分母。[核对页](../examples/eye-field/index.html)可展开各层分母，查看得片、对时、点位、瞬目及回放情况。

同一眼、保护段全绿且成片发软，经复核后可作“附近见绿就一定清楚”的反例。若有可判片而未发现发软，只报 0/可判张数。若要看能否重复，换一轮重新摆位，先复查瞬目、轻微前后晃动、拖影、参考质量和对时。结果不说明曝光瞬间的内部判定，也不检验运动追焦。

**若转连拍，另记每趟尝试、首张和后续。** a1「对焦」须机身判合焦才释放，不能只比已拍照片。「对焦+释放」通常优先释放，较暗或低反差的连拍首张才优先对焦，后续仍优先释放。仅 AF-ON 时还要核 [a6「失焦释放」](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_af_activation_212.html)。[d13](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmd_view_all_in_continuous_mode_242.html) 关闭会连拍空白，打开也不保证连续可判。[照片闪烁消减](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/psm_photo_flicker_reduction_143.html)可能延迟响应，低速和普通高速连拍可逐张变暗，高速延长则首张变暗。FLICKER 旁的绿色提示不算眼框。[d14](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmd_release_timing_indicator_243.html) 的高速画面捕捉+释放提示也不能当作合焦或精确时钟。
