# NFView 滑动比较时，对焦框属于哪张照片？

**按受测网页源码，分界线改变底图，整套 AF 框仍来自当前图 B。** 用 7744 作参考图 A、7740 作当前图 B，分界居中时，B 有 12 个框完整落在 A 一侧。其中 M10、M11 在 A 的记录里根本没有。反过来，A 记录了 G10、G11，B 没有，左侧也就看不到这两个对应框。

[拖动分界线试一试](../examples/overlay-audit/swipe.html)　·　[逐格坐标](../examples/overlay-audit/layers.csv)　·　[交换照片与同图对照](../examples/overlay-audit/swipe.csv)　·　[方图旋转](../examples/overlay-audit/rotation.csv)　·　[复算脚本](../afnight/overlay_audit.py)　·　[英文复核草稿，未发送](../examples/overlay-audit/upstream.md)

若要按记录框看哪张照片的眼睛最清楚，先关闭比较，让每张照片独立显示，等它自己的详情加载后再看框。比较模式下可以先关掉 AF 叠加，按同一解剖部位盲评。工具中的[框线颜色可以设置](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/README.md#L101-L104)，不能用来重建[机身显示的绿框](sync.md)。

## 这次实际核了什么

[原来的三种投影](../../af-lab/docs/z5-metadata.md)比较格点落在哪个坐标。本次检查两层信息能否归给同一张照片。核查时 [NFView 主线提交](https://github.com/harrymings/NFView/commit/332209d8bdc03e64fa86305ed67d57761ce2e012)仍为 `332209d8bdc03e64fa86305ed67d57761ce2e012`。[项目说明](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/README.md#L48-L56)列出 Z5II 的 0402 和网页比较功能，[使用指南](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/REVIEW_GUIDE.md#L17-L23)说明 A 是固定参考，B 可以切换，多点位置为近似值。

- **实际执行了两个上游 Python 函数。** 用 [11 份 CC0 数值夹具](../../af-lab/examples/z5/fixtures.json)中的 80 字节 AFInfo2、机型、字节序和方向，配合[实读内嵌 JPEG 尺寸](../examples/geometry/photos.csv)，调用完整的 [`recorded_focus_boxes` 与 `_apply_dx_crop`](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L280-L435)。按点名顺序核对每个归一化框的四条边，287 个框全部与独立算法相符，逐坐标容差 10⁻¹²。[核对记录](../examples/overlay-audit/verified.json)
- **前端是源码复算。** 查阅 React 源文件，并核对同一提交[随附网页入口](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/web_dist/index.html#L9-L10)所指的 [JS 文本](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/web_dist/assets/index-C1-hjZRZ.js)和 [CSS](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/web_dist/assets/index-D2F2riTL.css)。没有运行第三方应用、网页、RAW 解码器或安装包，没有截图。结论以这版源码、所列预览尺寸、两张图片及当前图详情均已加载为条件。没有检验其他界面、缓存切换瞬间或打包版本。

这 11 份都是旧样本，方向 1、AF-A、自动区域、无直接坐标。只复用了公开字段及尺寸。这里的 287 个框是跨文件重复计入的置位记录，不代表 287 个独立场景。核对通过说明算术能重现工具输出，真实 AF 格距和回放位置仍需[另行标定](geometry.md)。

## 一个不依赖 AF 格距真值的对照

[7744](https://raw.pixls.us/getfile.php/7744/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) 和 [7740](https://raw.pixls.us/getfile.php/7740/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%281%3A1%29.NEF) 的输出均为 4032 × 4032。前者记录 35 点，后者 39 点，交集 32 点。选同尺寸同方向，排除图像长宽变化对两层位置的影响。无需假设两张样片对准同一地物。

1. [后端](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/web_server.py#L615-L654)按单张预览尺寸解出框，和它自己的文件键放进同一份详情。[比较操作](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/App.tsx#L175-L188)保留 A 的键，分界设为 0.5，再选 B。[详情读取](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/hooks/useStudioState.ts#L77-L110)使用当前选中键。
2. [组件输入](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/App.tsx#L312-L349)有两张照片、一个详情对象和独立的 AF 开关。[图层顺序](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L678-L752)为 B 底图、覆盖左侧的 A 图，再画取自当前详情的 SVG 框。裁切只在 A 图的容器上，框是其后的同级元素。[CSS 裁切](https://www.w3.org/TR/css-masking-1/#propdef-clip-path)不会顺带裁掉同级元素，定位层在这里按[绘制顺序](https://www.w3.org/TR/CSS22/zindex.html)叠加。
3. 取 **1600 × 1172 CSS 像素**的假设视口，两侧面板关闭，底部胶片条显示，适合窗口、无平移。[源码算得](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L162-L182)可用宽高为 1576 × 1008，方图显示边长 1008，左上角 (296, 76)。[分界比例](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/frontend/src/components/ViewportCanvas.tsx#L474-L477)乘以视口宽度 1600，而非图宽 1008。

用第 10 列、M 行举例。按[机型表](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L12-L21)，M10 在 6048 × 4032 网格上的中心为 (2504, 3732)。方图不触发该版 DX 判定。换算到假设视口，横坐标为 `296 + 1008 × 2504 / 6048`，纵坐标为 `76 + 1008 × 3732 / 4032`。格宽 43.33、高 71.50，均超过前端最小边长 8。M10 的边界为 (691.67, 973.25)–(735.00, 1044.75)，M11 的右边为 778.33，都在中线 800 左侧。

|分界|视口坐标 x|完整落在 A 侧的 B 框|跨线|完整落在 B 侧的 B 框|左侧完整框中仅 B 有的点|
|---|---:|---:|---:|---:|---|
|3%|48|0|0|39|无|
|50%|800|12|6|21|M10、M11|
|97%|1552|39|0|0|K16、L15、L16、M10–M13|

分界到 97% 时已越过照片右缘 x = 1304，画面内的照片像素全来自 A。这时即使改变格距公式，只要 B 的框仍在照片内，它们就都在 A 上。统计的是矩形路径的位置，忽略描边粗细、像素取整、分界手柄和其他控件遮挡。两图互换后，50% 时左侧独有点换成 G10、G11。同图自比没有独有点。

这也可能是让用户把 B 的位置当作跨图参考的设计。风险在于把左侧框误归给 A。离线图附了一个对照开关，让两边只画属于自己的框。该选项仅供对比，受测代码未提供这一开关。

## 方图还存在一个方向歧义

[RAW 像素路径](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/imaging.py#L63-L95)可能选择内嵌 JPEG，并对该 JPEG 执行 [Pillow 的方向处理](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html#PIL.ImageOps.exif_transpose)，也可能解码 RAW。[框的方向](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L408-L433)取外层方向。RAW 的方向为 5–8 时，若预览与 AF 画布的“宽大于高”判定相同，函数把方向改成 1，否则保留外层方向。

保留 7740 的位图，只把外层方向改为 6，假设用 NEF 路径。4032 × 4032 不论像素是否已经顺时针转过 90°，尺寸都一样。该函数两次都把 M12 从 (2016, 3732) 转到 (300, 2016)。若像素也已旋转，两者匹配。若像素保持原方向，中心相差约 2426.79 个输出像素。**这两个方向 6 的条件均为构造，没有发现这样的实拍错位。** 对照用 7745 的 H8，横向 6048 × 4032 和旋转后的 4032 × 6048 可按尺寸区分，结果分别为 (1984, 2302) 和 (1730, 1984)。对方图需要知道实际应用过什么像素变换，尺寸本身给不出这一信息。

## 复算与许可

并列保留 `af-lab` 和 `night-lab`。在后者目录用 Python 3.10 及以上标准库运行。默认离线核对输入摘要、位图和三份 CSV。可另加 `--out ./overlay-replay` 写到新目录。若有按字节保存的[固定版 metadata.py](https://raw.githubusercontent.com/harrymings/NFView/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py)，第三条命令还会调用上游原函数。

~~~powershell
python -B -m afnight.overlay_audit
python -B -m unittest discover -s tests -p test_overlay_audit.py -v
python -B -m afnight.overlay_audit --metadata ./metadata.py
~~~

可选输入只接受 SHA-256 为 `eefbab6875ccb0f86283d601be8e5c8e25c0330f7b2a3bc945254ec4bcd708c5` 的原文件，换行也须一致。通过后由语法树取原样的两个函数定义和机型表，只提供所需内置对象、标准库及 [`.nef` 后缀](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/resources.py#L8-L12)。直接传入元数据字典，模拟路径不会被打开。未调用读图、元数据提取、回退或服务器。没有上游源文件时，[单元测试](../tests/test_overlay_audit.py)仍可核对示意页点集、表格、换位和方向。缺相邻夹具时会跳过全样本项。

NFView 的[许可证为 MIT](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/LICENSE)。本附录未附第三方源程序、构建产物或截图。图中点名来自 [raw.pixls.us](https://raw.pixls.us/) 的 [CC0](https://creativecommons.org/publicdomain/zero/1.0/) 数值，原片及字段摘要见前述夹具。没有新增照片或对上游发出消息。
