# 揭盲后逐张核对主卡评分与三卡方向

[打开合成演示](../examples/tri-join/index.html)　·　[双击入口](../join.cmd)　·　[三卡拍法](tri-target.md)　·　[原版盲评](../../af-lab/docs/field-guide.md)

**先确认两次处理用的是同一批原片。** 三卡报告按自然文件名排序，盲评有唯一快门计数时按快门计数排序。跨编号回卷时，同一趟的两个“第 1 张”可能是不同照片。本工具根据组别和实际读图文件名逐张对齐，把原盲评分和方向放在一起看。

## 双击使用

1. 在同一次三卡实拍中，先完成原版盲评。点击“完成并揭示分组”，再次保存最终评分 JSON，再用 [tri.cmd](../tri.cmd) 生成三卡报告。
2. 双击 [join.cmd](../join.cmd)。依次选择盲评页旁的 `manifest.json`、该会话揭盲后导出的 `labels-*.json`、同批三卡报告的 `readings.json`。前两份通过会话、完整性和完成标记检查后，才会出现第三个选择框。
3. 查看自动打开的本机网页。展开各趟，先核查文件、两种序号和原报告提示。输出在同级 `private/outputs/join/时间戳`。网页和 `report.json` 均含原文件名，请留在本机。工具无需打开照片或联网。

练习可依次选 [示例清单](../examples/tri-join/manifest.json)、[示例评分](../examples/tri-join/labels.json) 和 [三卡合成读数](../examples/tri-demo/readings.json)。练习清单和评分完全由程序填写，三卡观测来自配套的合成演示。共 18 张待测，特意交换 A01 前两张的盲评帧号。程序会标出两处序号差异。主卡有 2 张无法判断，方向也有 2 张未知，其中 1 张重叠。原版平面靶演示是另一批文件，不能拿来配对。

## 核对的边界

- 盲评用 `id` 找回评分，再按 `(run, file)` 匹配三卡的 `(group, file)`。组内文件名、扩展名和大小写须完全相同。同名 JPEG 和 NEF 同拍时，用实际读取的图像名，不能改用元数据来源 `metadataSource`。不同趟可出现同一文件名。
- A/B 和 MF 的文件集合都须逐项吻合。缺片、多片、歧义重名、演示与实拍混用、三卡中心超出已知盲评图像范围等情况会停止出表。NEAR 和 FAR 只出现在三卡侧，需人工核实。三组参考均不进入结果计数。
- **两份报告没有共同的原片散列。** 同名替换、另一机身复用编号、重搭机位、改过曝光或换过侧参考，都可能逃过核对。请按拍摄记录核查批号、机身、机位、首尾文件、帧数、参考和图像来源。无法确认时暂停联读。结果中的 SHA-256 只对应三份输入 JSON。完成标记也不能独立证明实际盲评过程。
- 实拍保护停用时整批方向记未知，主卡盲评照留。没有 `field_guard` 的旧记录会醒目标注，并用存档观测重查参考。参考原为未知、标定失败或重查不过，同样停用方向。待测照片只取原 `display`，不会将未知改填为近、中间或远。原可读方向与重查值冲突时停止出表，勿手改 JSON。
- 盲评同名配对未核实、缺少配对标记或缺少断点标记分别列明。单文件也可能显示配对通过。未标断点不能证明连续曝光。工具不推算遗漏帧，不用序号判断延迟或连续失焦。

## 怎样读表

各行是主卡独立盲评，各列是三卡方向，数值为张数。两种未知可以同时出现。三卡中间只表示未测出明确方向，不能代替清晰评分。不要从一张照片的方向推断主卡失焦原因。先看同一趟中哪些照片同时出现两种现象，再看下一趟能否重复。汇总表按张计数，较长的趟对汇总计数影响更大，不代表更多独立实验。

## 命令行复算

在 `night-lab` 目录执行，使用与三卡入口相同的 Python 环境，保留同级 `af-lab`。输出须用新目录。首条只生成合成示例，第二条可替换为本机三份 JSON 路径。

~~~powershell
python -B -m afnight.tri_join --demo --out ../private/join-demo
python -B -m afnight.tri_join --manifest examples/tri-join/manifest.json --labels examples/tri-join/labels.json --readings examples/tri-demo/readings.json --out ../private/join-check
python -B -m unittest discover -s tests -p "test_tri_join.py"
~~~

[示例逐张记录](../examples/tri-join/report.json)中的 `matrix` 和 `runs[].matrix` 行顺序为严格清晰、轻微发软、明显模糊、无法判断。列顺序为近、中间、远、未知。原盲评的 `mark` 依次为 0 至 3。
