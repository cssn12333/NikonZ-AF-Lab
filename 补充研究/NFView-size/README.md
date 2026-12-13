# 中尺寸照片和中心裁切，能只看宽高区分吗？

**只用宽高比例会遇到两种解释。** 以 Z50II 的 5568 × 3712 为起点，输出 4176 × 2784，可能是把完整视场缩小到 75%，也可以是从原尺寸中心截取 75% 的宽高。前者要按比例缩放，后者要减去边缘。两种处理会把同一个记录框放在不同位置。

本项测的是 NFView 两份固定代码中的读取函数。用完整文件验证大图分支，用另造的空白 JPEG 单独检验上述两种几何假设。没有启动应用或查看屏幕叠加。不能由此宣称真实用户的中尺寸照片一定错框。建议先向维护者[询问尺寸判断规则](report.md)。

## 真实的七份大图

在[同一组 Z50II 文件](../Bitmap-columns/README.md)上单独调用 `recorded_focus_boxes`，读前读后检查整件散列。用主图方向变换后的实际尺寸传入函数，使用 ExifRead 3.5.1。图片本身不修改。六张位图和一张直接坐标均为 0402、区域模式 197。测试把依赖的 `RAW_EXTENSIONS` 常量从各自的资源文件读出，未加载界面和图标。[逐图记录](real.csv)只列返回数量与首框中心，横纵坐标以方向处理后的图像为准。

|版本|位图|直接坐标|
|---|---|---|
|[0.1.0-beta.4 预发布源码](https://github.com/harrymings/NFView/blob/e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d/nfview/metadata.py#L21-L66)|六份均为空。虽有 Z50II 点阵表，先检查到记录宽高为零就退出|1 个框|
|[开发版 332209d8](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L351-L375)|六份依次返回 29、41、34、49、42、49 个，共 244 个。按机型补齐画布|1 个框|

开发版返回的 245 个中心与其网格公式或记录矩形经方向变换后的预期相符，最大绝对差小于 10⁻⁸ 像素。这只说明复算一致。没有尼康回放坐标作为外部准确度参照。这里同一批文件已在点阵试验用过，不累计为更多照片。

## 哪一步会改变框

[开发版读取主图](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/imaging.py#L63-L81)对普通 JPEG 处理方向。网页后端[传入主图尺寸](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/web_server.py#L614-L621)，元数据函数[调用裁切处理](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L408-L415)。在[尺寸判断](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/metadata.py#L280-L304)中，若横、纵比例都在 0.55 至 0.85，就按中心裁切处理。这里的尺寸指交给读取函数的图像尺寸，浏览器窗口缩放比例不参与计算。

[Z50II 规格](https://onlinemanual.nikonimglib.com/z50II/zh-cn-prc/15-08.html)中的 DX 中图、[Z5II 规格](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/specifications_379.html)中的 FX 中图均落在这个区间。规格给出的是照片尺寸，未规定中图保存的 AFInfo2 内容。故以下采用明确假设。保持记录和视场不变，只改变输出采样尺寸。为便于审查，直接矩形和单点位图的中心及宽高故意设为同一数值。

|相同视场的合成中图|按比例计算的中心|实跑读取函数的中心|两者相距，输出像素|
|---|---|---|---:|
|Z50II，4176 × 2784，C13|(2478, 748.5)|(2608, 534)|250.82|
|Z5II，4528 × 3024，D16|(3042.62, 868.5)|(3304, 654)|338.12|

举例，C13 在大图的中心为 (3304, 998)。保持画面不变时，两轴乘 0.75。截取中心时，分别减 696 和 464。**只测正中心会漏掉这个区别**。中心位置恰好不动，框宽高仍会不同。边缘的测试框还可能直接消失。

[42 项结果](synthetic.csv)共两种机型、两种记录方式、三个位置、各三档尺寸，再加六个 Z5II 的 DX 大图裁切对照。

- 大图和小图共 24 项，框中心和宽高均符合保持视场的假设。
- 中图 12 项。四项中心偏移，四项边缘框消失，另四项中心相同但宽高不同。表中 `status` 比较中心或缺失，`size_status` 另比宽高。
- 明确假设中心裁切到 3984 × 2656 的 Z5II 对照里，四个有效框正确，两个在画外的框被剔除。不能为了通过缩放测试而一律删除裁切处理。

## 另查 20 份真实 NEF 的方形与宽幅裁切

这次直接用 [NFView 的读图函数](https://github.com/harrymings/NFView/blob/332209d8bdc03e64fa86305ed67d57761ce2e012/nfview/imaging.py#L63-L96)打开 [raw.pixls.us](https://raw.pixls.us/) 的 Z5II 11 份和 Z50II 9 份 CC0 原件。20 份实际都选到相机内嵌的全尺寸 JPEG，再按原函数传尺寸和读取结果。方向均为 1。这批是不同画幅的真实文件，不能替代上一节缺少的 M 档 JPEG。

[按文件结果](nef-frames.csv)的差值单位为输出像素。保持同一网格步长或同一记录矩形，参照解将 CropHiSpeed 中的起点和 CropArea 的边距相加，再减原生画幅边距，裁切边界外部分后取中心。全部 20 份的偏移都与居中裁切相符。这里比较 **程序实际返回的中心与这个参照解**，不把参照解当作机身显示真值。

|机身和画幅|原件|框数|中心距离中位数|最大值|
|---|---:|---:|---:|---:|
|Z5II 原生 FX|3|64|0|0|
|Z5II DX|3|66|0|0|
|Z5II 1∶1|3|102|173.33|346.67|
|Z5II 16∶9|2|55|89.66|134.49|
|Z50II 原生 DX|3|3|0|0|
|Z50II 1∶1|3|3|2.67|2.67|
|Z50II 16∶9|3|3|1.42|1.42|

零按两位小数取整。方形和宽幅都保留一条轴的原始跨度，实际未触发上述要求两轴同时缩小的分支。此时观察结果与整幅横纵分别缩放吻合。Z5II 位图的点群较宽，偏心位置尤其敏感。Z50II 均为靠近中心的直接矩形，更应留意宽高。以 [7765](https://raw.pixls.us/getfile.php/7765/nice/Nikon%20-%20Z50_2%20-%208bit%20compressed%20%281:1%29.NEF) 为例，记录画布 5568 × 3712、实际主预览 3712 × 3712，记录矩形 278 × 276。读取函数的宽约 185.33，高仍为 276。按去左右边缘计算宽则为 278。中心只差 2.67 像素，不能代表整个框相同。样本中压缩形式不同的多张图有相同框，不能把 296 个框当成 296 次独立对焦。

[原件复算脚本](nefcheck.py)使用本组同一开发版，另需安装 rawpy 0.28.0、OpenCV 5.1.0、NumPy，准备 ExifTool 13.68 与 AF Lab v0.2.0。按该版 `night-lab/examples/afcompat/sources.csv` 的 20 个数字文件名提供原件，程序查验整件散列，输出逐件表和 296 框明细。读取环境可能影响内嵌主图的选择。

```powershell
python -B ./nefcheck.py C:/sources/NFView ../../night-lab C:/tools/exiftool.exe ./nef-out --inputs D:/sources
```

## 样本缺口

按已取样的 JPEG 主图和文件头去重，Z5II 的 127 份均指向 6048 × 4032，Z50II 的 24 份均指向 5568 × 3712。前者只有两份完整主图，后者七份，其余仅有头部。没有命中真正的中图或小图，不能从这些材料估算影响比例。

## 离线复核

[replay.py](replay.py)需要已取得的可信 NFView 代码目录，提交 `332209d8bdc03e64fa86305ed67d57761ce2e012`，程序先核对两份源码的 SHA-256。用 Python 3.13.7、Pillow 12.3.0、[ExifRead 3.5.1](https://pypi.org/project/ExifRead/3.5.1/)复核。程序在当前目录的临时子文件夹生成空白 JPEG，读取实际像素尺寸和 MakerNote 后调用原函数。只留下指定的新 CSV，不联网，不需要真实照片。

```powershell
python -B ./replay.py C:/sources/NFView ./results.csv
```

另有可选的[整件复核程序](realcheck.py)。只在已有授权的七份 JPEG 上运行。脚本按散列识别样本，利用并列的 Bitmap-columns 位图索引及矩形数据独立计算预期，比较返回的每个框中心。开发版的 245 个和 Beta 4 实际返回的 1 个均已逐项比较，单轴最大绝对差均小于 10⁻⁸ 像素。Beta 4 源码对应 `e2c24ee3dd118aaab821f0f65a2d8e2a2f69cd5d`。

~~~powershell
python -B ./realcheck.py C:/sources/NFView D:/sources
python -B ./realcheck.py C:/sources/NFView-beta4 D:/sources --beta
~~~

若以后实拍，固定机位、原生画幅、光圈、焦位和单点选择，拍 L、M、S 三种 JPEG，再补一次真正的裁切。单点放在偏心位置，画面上要有可辨识的几何标记。先核实各图的记录画布、标志与位置，再比较相同标记的归一化位置。若中图实际已把坐标换到另一画布，需按新记录重算。本组没有把合成位图当成相机的单点实拍方式。
