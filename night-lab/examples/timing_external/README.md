# 电调透镜外部复核数据

数据取自 Daisuke Iwai、Hidetoshi Izawa、Kenji Kashima、Tatsuyuki Ueda、Kosuke Sato，[Speeded-Up Focus Control of Electrically Tunable Lens by Sparse Optimization](https://doi.org/10.1038/s41598-019-48900-z)，Scientific Reports 9, 12365 (2019)，图 1b。© The Author(s) 2019，原图及本目录据其重新读图、计算、绘制的衍生数据和结果图采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。不含论文及原图。

[说明和复算方法](../../docs/timing_external.md)列出定义、限制和出处。这些是电调透镜的图线读数。相位由本项目另行抽取。没有尼康相机实测值或模拟相机数据。

|文件|内容|
|---|---|
|protocol.json、calibration.json|本地事先约定的检验和看过图版后确定的取样坐标|
|samples.csv|三个横向偏移位置，每条曲线各 80 点。error_pct 为相对终值的有符号偏差，按带符号的阶跃幅度归一。nearest_pct、farthest_pct 为墨迹到终值的绝对偏差极值。裁切点不填数值|
|dense.csv|读图结果。unknown_crossings 统计墨迹跨越容差边缘的点数。suffix_ms 为空表示观察结束仍未见连续达标至末点|
|phases.csv、summary.csv|三个容差下的中心读法逐相位明细及全部读法汇总。up、down 指电流上升和下降。n 与 valid_suffix 之差为缺少可比末段的组合数。未见连续两次的数量为 valid_suffix 减 observed_pair|
|posthoc.csv、posthoc_cases.csv|事后检查的各容差汇总和 ±10% 明细。quiet_followup 要求首次达标后仍有采样且未再看见越界。strict 另要求所有稀疏点均能确定标签，并仅用有明确密集读图证据的点判断错误|
|results.svg|事后选例与主分析结果。原始采样率和本项目读图间距不同|
