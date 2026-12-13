# Z5II 收光圈后，怎么分清焦移和自动对焦误差

**先分两次问。** 固定对焦，只变光圈，最清楚的位置会不会移动？固定拍摄光圈，让相机重新对焦，清楚的位置还在靶心吗？

用 [NIKKOR Z 24–120mm f/4 S][lens] 的 85 mm、f/4 做[静态 AF-C 对照](../../af-lab/docs/field-guide.md)很合适。f/4 已是这支镜头的最大光圈，无法先用 f/1.8 对焦、再收到 f/4 拍照。若这一组也反复变软，先查目标、抖动与每次合焦的重复性。换上 f/1.8 定焦拍 f/4，才有从更大开口收至 f/4 的可能。**设定相同的 f/4，只控制了拍摄光圈这一项，无法保证测距时的开口、透光率和驱动行为相同。**

## 一支镜头先试 8 张

这组单张只做静态排查。前 6 张查改变光圈的影响，最后 2 张分别查一次 AF-S 和 AF-C 落点。第一轮不够估命中率。

- 变焦锁在 85 mm，试 f/4 与 f/8。唯卓仕 85 mm 或美科 35 mm 若确认是 f/1.8 版，试 f/1.8 与 f/4。以下用“大”“小”指物理开口。每换镜头、焦段、距离或光圈组合都另起一组。
- 三脚架固定，靶心正对相机，先试 85 mm 约 2 m 或 35 mm 约 0.9 m。用[平面靶](../../af-lab/examples/target.html)中央高反差纹理作唯一对焦目标。两侧紧邻靶心、在对焦框外各放一条有重复细纹的斜尺，零线与靶面共面。两尺各与靶面约成 45°，一条上端远、一条下端远，都标出近负、远正。每隔 10 mm 画一格，沿光轴约隔 7 mm。只报格数，别把尺上长度直接当轴向误差。
- 使用不闪烁的亮光、照片单张、M 曝光、固定 ISO 和白平衡。每个光圈预设一个足以防抖的快门速度，使两档靶面亮度接近且不溢出。保持显影、锐化、防抖和快门类型一致。记录机身与镜头全称、固件、光线、快门和起焦方向。先试拍检查斜尺两端是否明显较虚，若整条同样清楚，延长斜尺或缩短拍摄距离后重开一组。

|张次|动作|要保留的对照|
|---|---|---|
|1、2、3|MF，用大光圈放大对准中央，只用机身拨盘切换光圈和预定快门，拍大 → 小 → 大|中途不动对焦环，不变焦，不待机。第 3 张检查能否回到第 1 张|
|4、5、6|仍为 MF，改在小光圈重新精调靶心，必要时按住[预览][preview]核对，拍小 → 大 → 小|三张之间不再调焦。第 4、6 张给出小光圈下的靶心参考|
|7|小光圈，照片 AF-S、中央单点，关闭主体侦测。从轻微偏近重新启动 AF，合焦后保持到拍摄|与第 4、6 张比。拒拍、未锁定分别记录，别补好片替代|
|8|小光圈，改照片 AF-C，同样单点、同侧起焦，持续驱动约 1 秒并按住至拍完|仍与第 4、6 张比。另记触发和释放优先设置|

若沿用原指南的“仅 AF-ON”，第 7、8 张用 AF-ON 启动对焦，两次都按住约 1 秒再拍。尽量匹配释放优先设置，若设定不同，先把它当成两个条件。每次先确认已离开上次焦点，再重新对焦。拍完这 8 张，若有值得追查的差别，从偏远侧起焦再拍一轮，交换两种 AF 的次序。分组报告拒拍与无法判读，保留所有原片。

### 什么结果能推翻猜测

先遮住张次和参数，逐张看中央相同细节，在两条尺上各圈出**并列最清楚的一段**。按近负远正读数，取包住两段的区间。两尺指向相反、最清处碰到尺端、画面抖动或找不到相同纹理都记未知。事先约定，只有两个区间之间还空出至少一整格才报方向。

1. **查收光圈。** 第 2 张比第 1、3 张都偏远，并且第 4、6 张比第 5 张也都偏远，才支持这两次收小开口对应的最佳位置向远处移。偏近同理。第 1 与 3、4 与 6 的区间应各自重叠并覆盖零线。若返回时漂了、两次方向不一致，或只是清晰带变宽，均不足以支持稳定焦移。清晰带重叠也不排除更小的变化。
2. **查重新对焦。** 第 4、6 张的最清区间都须覆盖零线，且中央细节确实清楚。第 7 或 8 张若落在两张参考同一侧之外，中央也变软，才提示该次 AF 拍摄有残余偏差。若第 2 张偏、第 7 和 8 张却回到零线，就不能说这种静态变化必然造成 AF 照片失焦。没有手动组的变化而 AF 单独偏，也不能用收光圈解释全部差异。
3. **查测量本身。** MF 期间只保证人没有在组内重新发出调焦要求。若机位、构图比例或可读的镜位码变化，先查这些干扰。即使码值相同也无法保证镜组绝对不动。两条尺还会受场曲、图案投影和照度差影响。这里测的是整套相机在改变光圈后的净变化，无法剥离镜头自身球差、机内补偿和微小机械移动。

[三卡法](tri-target.md)只在几个固定深度比较纹理。以 85 mm、主卡 3 m 为例，按相同的 4 px 几何弥散直径设计，f/1.8 的近卡前移约 51 mm，f/4 需约 111 mm。两档共用一套摆位和参考，近远分数比可能只因景深而变。**不要把本组 8 张放进三卡或原版 A/B 盲评目录。** 要继续查 AF-C 持续驱动，按原指南另拍同光圈、同距离的每趟对照。要加三卡，每个条件单独摆位、重拍三组手动参考。

## 光圈、对焦和曝光之间还差哪些证据

这里把工作光圈限定为**相机取得某一次 AF 测量时，镜头光圈实际开到多大**。从构图到曝光可能有多次测量。曝光时设定的 f 值、屏幕预览的亮度、按键时看到的入瞳大小，都不能独自还原每次测量的开口。

|现象|可检验的解释|
|---|---|
|收小光圈，前后更多位置看着够清楚|在同一观看标准下，景深通常扩大。最佳位置可以不动。仅看背景变清，无法定位峰值|
|对焦设定不动，收小光圈后，最佳位置反复向同侧移动|这是本文要查的焦移。残余球差可使不同孔径的最佳焦点不同，见 [蔡司的光学说明][zeiss]。Z5II 的[焦距变化拍摄][stack]则会主动逐张改变对焦距离，用于堆栈|
|重新对焦后靶子大小或取景范围改变|这是对焦呼吸，可能让固定裁片换了纹理。变焦时焦点漂移又是另一个问题，测试中应锁住焦距|
|同一拍摄光圈下 AF 与手动最佳参考不同|包含测量、镜组执行、触发到曝光间的变化及参考误差。AF-S 锁定和 AF-C 持续调整都不能单独证明曝光时靶心最清楚|

按[光圈值的几何定义](https://www.edmundoptics.com/knowledge-center/application-notes/imaging/lens-iris-aperture-setting/)，同焦距、远物、实际开到标称值时，f/1.8 的有效孔径面积约是 f/4 的 (4/1.8)² ≈ 4.94 倍。这个比值没有计入透光率、测量积分时间或相位检测所用光束范围。不能据此把 AF 误差、速度或命中率乘除 4.94。

### 官方能确认的范围

- [Z5II 对焦指南][focus]规定，照片 AF-S 合焦后锁定，默认对焦优先。AF-C 在持续触发期间调整，默认释放优先。微点只支持照片 AF-S。还需记录 [a1][a1]、[a2][a2] 和 [a6][a6]，特别是仅 AF-ON 下的失焦释放。手册也提示未合焦时有时仍显示绿色。
- [d10][d10] 管理取景色彩和明暗，[f2 的预览][preview]可查看景深。另一个机型 [Z8 的 a14][z8] 明写开启最大光圈即时取景后全按快门再收至设定值，释放可能稍迟。Z5II 的 [a14][a14] 管的是 AF 模式下的手动对焦环。不能把同一菜单号或 Z8 的时序照搬过来。
- [Z5II 官方变更记录][fw]里，C 1.11 调整待机定时器到期时的光圈行为，C 1.20 解除的是录像时 S 模式的光圈限制。这里的 S 是快门优先曝光，与照片 AF-S 无关。记录实际版本，避免在一组三张中间待机。
- [规格][spec]的 −10 EV 条件包括 20℃、ISO 100、照片 AF-S、中央单点和最大光圈 f/1.2 的镜头。[2025-04-03 发布稿][release]所说较 Z5 对焦时间约缩至三分之一，是 EV 10、24–70mm f/4 S 在 70 mm、A 模式、照片 AF-S 中央单点。两者都没有给出这三支镜头的 AF-C 时序或焦移量。

常听到的“设 f/4 就用 f/4 对焦，设 f/8 就在 f/5.6 对焦、曝光才收至 f/8”，有其他机型的观察线索。[2025-08 的尼康俱乐部用户帖][club]展示的是一代 Z5 配 40mm f/2 取景时叶片在 f/5.6 附近停止继续收小。发帖人也注明没有查到解释这一现象的官方依据。[Ed Dozier 2024-03-08][dozier]在 Z9 加 FTZ II 上用慢动作计镜头距离窗移动时间，和逐次测量 AF 时的光圈大小还有区别。**截至 2026-12-13，未找到 Z5II 配本文三支镜头在照片 AF-S、AF-C、首张与后续帧的同步开口记录。** 全程全开、统一 f/5.6 边界、两种 AF 使用同一开口，均不能当作这些组合的已知条件。

若要直接查机械动作，可从不挡靶心的固定角度，用另一台设备慢动作记录镜头正面。固定焦距、照明、机位和起始对焦距离，分别观察构图、按 AF-ON、单张曝光前后、连拍和松键。另拍按预览的状态作参照，记录帧率。只报告可重复看到的开合及先后。侧看入瞳大小受视角和对焦位置影响，按键也不等于曝光时刻。没有同步 AF 测量和曝光时间标记，不能从视频读出精确工作 f 值，没拍到动作也不能排除短暂变化。

## 哪些样本真的接近这套器材

### 同款机身与镜头，照片里能读到什么

[Fotopolis 2025-04-07 的 Z5II 样片][foto]正文把镜头分别写成 24–120 和 24–105。这里按文件头核对。原[镜位研究](lens.md)里该页的 8 份 Z5II 加 24–120/4 S 样本，重读 EXIF 得 7 份 f/4、1 份 f/5。另按网页列出的 24 mm、f/5.6 和 f/8 条件各取一个公开 JPEG 头，均为 NIKON Z5_2、机身版本读数 01.00.d1、NIKKOR Z 24-120mm f/4 S、镜头版本读数 1.0.0、AF-S。以下两份单列，未加入原有 8 份。

|样片|快门|ExifIFD 的 FNumber|LensData 0x38 原值|按 ExifTool 13.68 换算|
|---|---:|---:|---:|---:|
|[DSC_0282][ex56]|1/320 s|5.6|1344|5.657|
|[DSC_0271][ex8]|1/500 s|8|1412|6.396|

两份 LensData 的 0x36 原值都是 1152，对应最大光圈 f/4。[ExifTool 源码][pm]将 0x38 也称为 FNumber，并按 `2^(码值/384 − 1)` 换算。第一行与常见档位标称值相近。第二行的差别已超出小数显示舍入。**这不证明相机以 f/6.4 对焦，也不证明实际曝光偏离了 f/8。** 未见这一字段的官方采样时刻、物理标定或 AF 关联定义。没有证据表明两张照片固定了同一目标和焦位，无法用来量焦移。更多例子见[光圈字段复核](aperture-data.md)。

复查只取各 JPEG 的字节 0–65537，复用[原提取程序](../afnight/lens_extract.py)的 `tiff_and_version` 函数取 APP1 中的 TIFF，核对 Nikon MakerNote 和 108 字节的 LensData 0802，另读 `FNumber`、`MaxAperture`，保留重复标签。核对 `ExifIFD:0x829d` 与 `Nikon:0x0098` 内相对偏移 0x38 时分开记组。两份前缀的 SHA-256 按表格顺序为

~~~text
DSC_0282  561510756743477bafba3706ebf66adb7c561c4e37ad5abcb04f9011b93d15fd
DSC_0271  127a85872b0f97cecb95f6e27dddf32dae46f8118839ef96604b4c00384b9a18
~~~

### 公开光学测试能缩小哪些疑问

|镜头|能追溯的观察|仍缺什么|
|---|---|---|
|NIKKOR Z 24–120mm f/4 S|[尼康 2021-10-28][nikkor]说明使用双 STM，并在设计上减小了变焦时的对焦位置变化和调焦时的视角变化。[Cameralabs 2022-01-18][zoomtest]的 Z7 测试对比了 24 和 120 mm 的 f/4、f/5.6 裁片，作者只在 24 mm 指出轻微向背景偏移的迹象|前两项设计目标与收光圈焦移不同。24 mm 的迹象无法外推到 35、85 mm，也不能从其他焦段未点名推断零焦移|
|[美科 35mm f/1.8 Pro Z][meike]，型号待核|[Digital Camera World 2026-02-02][meiketest]在 Z8 上展示分光圈锐度和照片，评价中心全开锐度及 AF 表现良好|未找到这台 Z5II 组合上固定对焦往返收放光圈、再逐档重对焦的配对结果。全开中心锐不代表收光圈时最佳位置不变|
|[唯卓仕 AF 85/1.8 Z][viltrox]，版本待核|[Cameralabs 2021-04-07][vtest]在 [Z7 上测试][vbody]，文题称 II。作者从 f/1.8、f/2.8、f/4 的前后景变化判断有轻微焦移迹象。[Martin 2023-08-27][vtest2]的 Z6 评测未见明显焦移，却观察到较大呼吸|样本、固件、物距和判据未统一，无法认定是同版镜头。不能按标题给用户的 Z 口镜头添加 II 后缀，也不能仅据两篇评价裁定有无焦移|

有两组可借鉴的尼康机身研究。Jim Kasson [2018-11-10 的 Z7 + FTZ + 105mm f/1.4 试验][k1]把一次对焦后的光圈序列与重新 AF 的序列分开。作者看到重新对焦时偏移减少。[次日的 240 次静态曝光][k2]交替从近、远侧起焦，比较多种 AF-S、AF-C 和释放优先设置，但都在全开下完成。均有作者的测量图，未据此推算 Z5II 工作光圈或合焦率。

另按镜头、对焦模式和 fnumber 重新统计 Tony-Liu217 [Z8 C3.11 实验的逐帧表][ztable]，版本 04.24，2026-12-12，共 1,651 帧，哈希见[原复核](../../af-lab/docs/z8-audit.md)。500mm f/5.6 PF 的 55 帧 AF-S、1,397 帧 AF-C 全为 f/5.6。唯卓仕 **50mm f/2** 的 117 帧 AF-S、82 帧 AF-C 全为 f/2。每支镜头只有一档记录，表内没有同步的开口轨迹。尽管有逐帧读数，这组数据也无法回答收光圈造成多大偏移。

[lens]: https://imaging.nikon.com/imaging/lineup/lens/z-mount/z_24-120mmf4s/
[preview]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmf_custom_controls_shooting_259.html
[zeiss]: https://www.zeiss.com/photonics-and-optics/us/photography/content/manual-focusing-with-af-camera-system.html
[stack]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/psm_focus_shift_shooting_161.html
[focus]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/focus_37.html
[a1]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_af-c_priority_selection_207.html
[a2]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_af-s_priority_selection_208.html
[a6]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_af_activation_212.html
[d10]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmd_view_mode_photo_lv_239.html
[z8]: https://onlinemanual.nikonimglib.com/z8/en/csma_maximum_aperture_lv_217.html
[a14]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csma_manual_focus_ring_in_af_mode_220.html
[fw]: https://downloadcenter.nikonimglib.com/zh-cn/download/fw/601.html
[spec]: https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/specifications_379.html
[release]: https://www.nikon.com/company/news/2025/0403_imaging_01/
[club]: https://photohub.nij.nikon.com/questions/wfru4mvvq3uxd3wc
[dozier]: https://www.photoartfromscience.com/single-post/focus-speed-slowdown-at-different-lens-apertures
[foto]: https://www.fotopolis.pl/testy/aparaty/38556-nikon-z5ii-pierwsze-wrazenia-i-zdjecia-przykladowe-raw
[ex56]: https://www.fotopolis.pl/images/3/9/0/240390-DSC_0282.JPG
[ex8]: https://www.fotopolis.pl/images/3/8/7/240387-DSC_0271.JPG
[pm]: https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5890-L5909
[nikkor]: https://www.nikon.com/company/news/2021/1028_lens_02/
[zoomtest]: https://www.cameralabs.com/nikon-z-24-120mm-f4-s-review/2/
[meike]: https://meikeglobal.com/products/3518proz
[meiketest]: https://www.digitalcameraworld.com/cameras/lenses/meike-35mm-f-1-8-pro-af-review
[viltrox]: https://viltrox.com/pages/af-85-1-8-z
[vtest]: https://www.cameralabs.com/viltrox-af-85mm-f1-8-ii-review/2/
[vbody]: https://www.cameralabs.com/viltrox-af-85mm-f1-8-ii-review/
[vtest2]: https://phillipreeve.net/blog/review-viltrox-af-85mm-f-1-8-z/
[k1]: https://blog.kasson.com/nikon-z6-7/z7-with-105-1-4-focus-shift-pinpoint-and-single-af-accuracy/
[k2]: https://blog.kasson.com/nikon-z6-7/z7-w-105-1-4-static-focus-errors-in-various-af-modes-revisited/
[ztable]: https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/blob/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official/frames_cleaned.csv
