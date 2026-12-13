# 联机画面能替 Z5II 记录 AF-C 绿框吗

**想判断“这张照片曝光附近，机身背屏是绿的吗”，先保留[拍屏和实体编号](sync.md)。** 现有公开材料支持在电脑上观察当前对焦点和曝光参数，也支持从部分预览数据中分开读出框、跟踪和对焦结果。没有找到把 Z5II 的背屏颜色、原片标识和该次曝光时刻同时交给用户的保证。只有联机录像时，可单独研究软件显示了什么。原配对表的背屏颜色保留未知。

这是对[联机工具清单](../../af-lab/docs/landscape.md)的只读复核。没有接相机、运行上游软件、登录或测试 USB、无线及 HDMI。以下把文档承诺、代码推演和待做的实拍检验分开。

## 软件画出绿框的条件

[Z5II a10](https://onlinemanual.nikonimglib.com/z5II/en/csma_focus_point_display_216.html) 开启 AF-C 合焦显示时，绿色表示机身判断主体合焦。关闭后，即便机身判断合焦，活动点也不会依此变绿。[对焦说明](https://onlinemanual.nikonimglib.com/z5II/en/focus_37.html)还提醒，无法合焦时也可能显示绿色。因此至少要分开记录框的位置、谁画的颜色、曝光附近的时间范围和最后照片的清晰度。

开源例子可以检查到绘图这一步。[OpenZCine d10c5cb6](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/README.md#L48-L57) 列出 Z5II 支持监看与控制，[固定依赖](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/opencine-pins.txt#L1-L6)为 OpenCine 09ac86b4。后者的[扩展预览头说明](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/PTPLiveViewObject.swift#L499-L514)引用 ZR 原始记录，[解析器](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/PTPLiveViewObject.swift#L615-L682)分别解释对焦结果、镜头驱动、主体侦测、跟踪和框。尚未用 Z5II 实拍连拍验证这套解释。这里的对焦结果来自预览头，不能直接套用原片中同名字段的编码。

沿 [iOS 主框选择](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/ios/Runner/NikonFocusMarks.swift#L57-L73)、[显示条件](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/ios/Runner/NikonFocusMarks.swift#L98-L148)和[着色](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineCameraControls/Assists/MonitorOperatorFocusLayer.swift#L68-L124)核对，再看 [Android 显示入口](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/Apps/Android/app/src/main/kotlin/com/opencapture/openzcine/LiveFrameMetadataOverlays.kt#L237-L247)、[状态合并](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/Apps/Android/app/src/main/kotlin/com/opencapture/openzcine/NikonFocusOverlay.kt#L97-L159)和[着色](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Android/camera-controls/src/main/kotlin/com/opencapture/opencine/cameracontrols/MonitorOperatorFocusLayer.kt#L35-L91)，两端都有同一条规则。列表第一框作为主框。只要对焦结果为合焦、跟踪已激活这两个条件满足任意一个，主框就使用确认色。其余有效框在这条绘图路径中统一使用确认色。

|解析出的对焦结果|跟踪未激活时的主框|跟踪激活时的主框|
|---|---|---|
|合焦|绿|绿|
|未合焦|非确认色|绿|
|未知|非确认色|绿|

上表假设有效主框可见、没有其他颜色覆盖。这里只推演代码，不知道 Z5II 实际会给出哪些组合或频率。**只看软件的绿色无法反推出是哪一行。** 在原静态单点实验中，若已确认跟踪未激活，就只看中间一列。即使如此，非确认色仍合并了未合焦和未知。

[上游构造用例](https://github.com/erik-sutton95/OpenZCine/blob/d10c5cb63b23e2b678e35095eb376a96ce031f82/Tests/OpenZCineCoreTests/LiveViewFrameTests.swift#L117-L166)中双框样例选中索引 1，按上述主框规则绘制的是索引 0。另一个跟踪用例没有有效尺寸的框，不能当成实拍绿框截图。若要研究眼点，保留原框列表、选择索引和各状态，不能按“哪个框是绿的”挑眼睛。

## 曝光参数、拍摄进度和曝光时刻

- **NX Tether** 的[兼容表](https://nikonimglib.com/nx_tether/onlinehelp/en/05_tether_profile_camera_compatibility_versions_27.html)给出 Z5II 最低 2.3.0、Tether Profile 8。[实时取景说明](https://nikonimglib.com/nx_tether/onlinehelp/en/03_liveview_window_15.html)的第 4、19、22 项允许显示或隐藏当前对焦点和拍摄信息。[主窗口](https://nikonimglib.com/nx_tether/onlinehelp/en/01_the_nx_tether_window_2.html)有快门速度、光圈和 ISO。快门速度告诉你曝光多久，不能确定哪一刻开始。帮助未承诺取景框逐帧照搬 a10、可导出数值坐标或能对到原片。[提示音](https://nikonimglib.com/nx_tether/onlinehelp/en/03_notification_sounds_17.html)可表示下载完成，不能用来给曝光打点。
- **SnapBridge** 的[机型表](https://nikonimglib.com/snbr/onlinehelp/en/compatible_cameras_44.html)列有 Z5II。[无线实时取景](https://nikonimglib.com/snbr/onlinehelp/en/remote_photography_with_live_view_17.html)可以点选位置，视设置可能自动对焦。[蓝牙遥控](https://nikonimglib.com/snbr/onlinehelp/en/remote_control_photography_21.html)没有镜头画面。两种路径都缺少这里需要的逐张对应说明。
- **OpenCine** 的[预览时间码](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/PTPLiveViewObject.swift#L24-L49)是视频时间码。[接收循环](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/NikonLiveViewPump.swift#L168-L221)按应用接纳的画面递增计数，也处理重复帧、只接收头信息和机身繁忙。[拍摄进度](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/StillCapture.swift#L273-L281)中的[完成状态](https://github.com/erik-sutton95/OpenCine/blob/09ac86b414547f952403ed582da468f0c2636f8a/Sources/OpenCineNikon/StillCapture.swift#L522-L535)可以指整串结束。不能用第 n 个预览或一次完成通知去配第 n 张照片。
- **NICO v1.0.5** 的[预览解析](https://github.com/haecksenwerk/nico/blob/1631a27815eeff0a95ed1ccc21e56cfc0d39e51a/app/src/main/java/com/haecksenwerk/nico/ptp/PtpSession.kt#L492-L518)注释提及框中心，返回值仅带 JPEG 和坐标系宽高。[主动请求 AF 后的轮询](https://github.com/haecksenwerk/nico/blob/1631a27815eeff0a95ed1ccc21e56cfc0d39e51a/app/src/main/java/com/haecksenwerk/nico/camera/CameraRepository.kt#L265-L292)产生一次操作结果。[界面状态](https://github.com/haecksenwerk/nico/blob/1631a27815eeff0a95ed1ccc21e56cfc0d39e51a/app/src/main/java/com/haecksenwerk/nico/camera/CameraViewModel.kt#L220-L254)通常延迟两秒才恢复空闲，[可用按钮的绿色](https://github.com/haecksenwerk/nico/blob/1631a27815eeff0a95ed1ccc21e56cfc0d39e51a/app/src/main/java/com/haecksenwerk/nico/ui/components/FocusButton.kt#L24-L47)在这期间可以保留。它无法连续报告每次曝光的 AF-C 结果。
- **libgphoto2 29e59e2d** 的[尼康预览分支](https://github.com/gphoto/libgphoto2/blob/29e59e2d03620cb65da0ebde4ea4113a697757ca/camlibs/ptp2/library.c#L3995-L4017)把数据交给 [JPEG 提取函数](https://github.com/gphoto/libgphoto2/blob/29e59e2d03620cb65da0ebde4ea4113a697757ca/camlibs/ptp2/library.c#L3562-L3605)，后者给预览文件填入主机当前时间。[新增文件](https://github.com/gphoto/libgphoto2/blob/29e59e2d03620cb65da0ebde4ea4113a697757ca/camlibs/ptp2/library.c#L7226-L7236)可以携带路径，[拍摄完成事件](https://github.com/gphoto/libgphoto2/blob/29e59e2d03620cb65da0ebde4ea4113a697757ca/camlibs/ptp2/library.c#L7286-L7294)在该分支没有附带数据，还可能重新启动取景。这里没有把预览头状态和照片关联的键。

## 有没有更接近机身的记录

[机内回放](https://onlinemanual.nikonimglib.com/z5II/en/pbm_playback_display_options_296.html)可查拍摄所用对焦点位置和一串的首张、总张数，适合核对漏片。[NX Studio](https://www.nikonimglib.com/nxstdo/onlinehelp/en/the_bottom_toolbar_11.html)说明对焦失败时可能不显示点，裁切、缩放等编辑也可让点消失。回放中看不到对焦点时记未知，不能补成曝光时红框。

[HDMI 录制说明](https://onlinemanual.nikonimglib.com/z5II/en/recorders_89.html)允许把拍摄信息随外录画面保存，另一个选项控制机身显示屏是否保持点亮。手册这段讨论视频，没保证照片连拍时也能完整录到 a10 颜色，更没有给出传输延时。[d14 释放提示](https://onlinemanual.nikonimglib.com/z5II/en/csmd_release_timing_indicator_243.html)只针对[高速画面捕捉＋](https://onlinemanual.nikonimglib.com/z5II/en/release_mode_39.html)的 C15/C30，慢快门时不显示。这两档固定拍 JPEG，可能含预拍照片。普通连拍不能借用这个标记。

## 最少怎样验证一次

1. 先做[不联机的静态对照](../../af-lab/docs/field-guide.md)。若只关心机身显示，保留拍屏即可。已有 NX Tether 使用条件时，可另做以下对照。其帮助页注明需要 Nikon ID。记下软件和配置文件版本、连接方式及原片保存位置。[相机控制模式](https://onlinemanual.nikonimglib.com/z5II/en/uploading_pictures_102.html)会改变待机行为，不能预设联机没有影响。
2. 联机时先确认[机身按键可用、背屏未关闭](https://nikonimglib.com/nx_tether/onlinehelp/en/04_camera_menu_21.html)、[点击取景画面不触发动作](https://nikonimglib.com/nx_tether/onlinehelp/en/04_tools_menu_22.html)、[卡上保留原片](https://nikonimglib.com/nx_tether/onlinehelp/en/02_choose_a_destination_7.html)及 [d13](https://onlinemanual.nikonimglib.com/z5II/en/csmd_view_all_in_continuous_mode_242.html) 没有关掉连拍显示。沿用机身快门和 AF-ON。软件[开启 AF](https://nikonimglib.com/nx_tether/onlinehelp/en/02_enable_or_disable_autofocus_11.html)后点击快门会先对焦，帮助还写有未合焦限制，[一次点击可拍多张](https://nikonimglib.com/nx_tether/onlinehelp/en/02_take_pictures_12.html)。与机身 [a1 释放优先](https://onlinemanual.nikonimglib.com/z5II/en/csma_af-c_priority_selection_207.html)、a6 仅 AF-ON 下的松手对照分开。软件触发的照片不能混入原 A/B。
3. 先用纸靶、中央单点试 3–5 张。让手机同一帧看清背屏、电脑取景框及实体编号板。相机只拍纸靶和同一块编号板，避开电脑取景窗口。保留从离焦到稳定的变化。另做一次 a10 关闭的单点对照，再恢复原设置。若软件仍显示绿框，说明它在该条件下不能代替背屏。若整段恒绿、看不清变化或两路无法同录，也无法比较变色先后。试拍单列，不进正式分母。
4. 先盲评原片，再按[保护段](sync.md)逐帧检查。配对页只录背屏，软件另表。分趟报总照片数、两路各自未知数、同号重复数以及双方都能判读时的一致和冲突数。重复预览、失去目标、黑屏、缺邻号或窗口内变色均让受影响的一路记未知。不能用取景画面中的号码、桌面录屏的换号时间或文件到达时间替代直接拍到的实体号码。短测试即使全部一致，也只能说明这个配置下观察到的几个窗口吻合，不能保证曝光瞬间的颜色。

## 版本和复查范围

2026-12-13 核对的英文帮助页标记为 Z5II 6MO17711-04、NX Tether 2.6.1、SnapBridge 2.14.0、NX Studio 1.11.0。[来源与 SHA-256](../examples/live-status/sources.csv)记录 22 个官方 HTML 页面与 16 份公开源码或项目文档。官方页面可更新，散列针对当时取得的网页字节。开源链接固定到提交，可直接比较选框、着色与计时分支。未附第三方源码、照片或网页副本。
