# 复算输入与来源

[62 份整文件的来源及 SHA-256](inputs.csv) · [6 期视频原页及参考副本摘要](videos.csv) · [只读校验程序](check_inputs.py) · [第三方署名和范围](../../night-lab/docs/distribution.md)

`inputs.csv` 每行对应一份输入。`group` 是下面的分组，`path` 是整理时使用的相对文件名，`bytes` 是整文件字节数。`source` 指向上游，`kind=file` 是当时的文件地址，`landing` 需要从页面取文件。校验值对应研究时实际使用的副本。上游可能更新文件或限制访问。请遵守各来源的说明，勿将本清单当成对内容的再分发授权。

## 离线核对

从 Lab 仓库根目录运行。指定的目录本身就是相应分组的起点，例如 `hermes/metadata.json` 放在 `../hermes/metadata.json`。项目不自动下载、改名或修改文件。缺失、摘要不符及输入名不在清单中都会返回非零退出状态。

~~~powershell
python -B research/sources/check_inputs.py z5ii ../NikonZ-AF-Samples/nef
python -B research/sources/check_inputs.py z8 ../z8
python -B research/sources/check_inputs.py raw ../reviews --only DK-04.nef DK-06.nef PB-01.nef PB-02.nef
python -B research/sources/check_inputs.py hermes ../hermes
python -B research/sources/check_inputs.py forest ../forest --only benchmark/1000/ordinary-labels.jsonl
~~~

## 各分组用途

|分组|文件数|来源、选择及使用方式|
|---|---:|---|
|`z5ii`|11|[Z5II 测试集](https://github.com/cssn12333/NikonZ-AF-Samples)内含 [raw.pixls.us](https://raw.pixls.us/) 这 11 份标注 CC0 的 NEF。也可逐个按目录链接取得。|
|`raw`|20|另有 9 份 Z50II、5 份其他机身的原始 NEF，以及 [dkamera](https://www.dkamera.de/testbericht/nikon-z5ii/beispielaufnahmen.html) 和 [Photography Blog](https://www.photographyblog.com/reviews/nikon_z5_ii_review) 的 6 份评测文件。评测文件含 4 份 NEF 和 2 份 JPEG，RAW 复算只取前者。其余只读文件头的对照见[画幅清单](../../night-lab/examples/shift/catalog.csv)和 [Z50II 专项](../notes/z50ii/README.md)。|
|`z8`|3|Tony-Liu217 的 [Z8 实验 04.24 固定版本](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/tree/3e77842768520eded453d0a0907fa7e2c874fd68/data/4.24_official)，包括逐帧表、逐趟表及清洗清单。仓库列有 GPL v3。这里仅提供取数地址及校验值。|
|`hermes`|2|[Hermes 2009 走廊轨迹](https://doi.org/10.34735/ped.2009.14)和元数据。元数据在本组取名 `metadata.json`，保留 ZIP 不解压。用于[追焦复核](../verification/README.md)。|
|`basigo`|2|[BaSiGo 2013](https://doi.org/10.34735/ped.2013.6) 的单向走廊轨迹和元数据，供[另一批运动重放](../../night-lab/docs/transfer-site.md)。|
|`forest`|21|[forest-bird-af](https://github.com/aoyukkk/forest-bird-af/tree/e448bc11ad3d65b71c721482e33cc94fafb5ab5b) 的 20 份元数据和一份难例输入包。保留相对路径。元数据由 © 2026 forest-bird-af contributors 以 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供。图像另看[原作者的使用范围](https://github.com/aoyukkk/forest-bird-af/blob/e448bc11ad3d65b71c721482e33cc94fafb5ab5b/data/community-2026-10-24/README.zh-CN.md#使用范围)。只做鸟眼计数时无需难例图像 ZIP。|
|`focusstack`|2|Joe Knapper 的 [Bath 数据](https://doi.org/10.15125/BATH-01063)及 Pertuz、Puig、Garcia 的 [CVIA](https://sites.google.com/view/cvia/downloads) 焦点序列。对应[焦点栈复算](../../night-lab/docs/stack.md)。|
|`motion`|1|Levin、Weiss、Durand、Freeman 的 [CVPR 2009 数据](https://webee.technion.ac.il/people/anat.levin/)用于[运动模糊对照](../../night-lab/docs/motion.md)。清单取名 `original.rar`。|

## 视频与纸面证据

[六期清单](videos.csv)中 `page` 直达 DonkeyKane 在哔哩哔哩发布的原页。[逐期核查](../../af-lab/docs/landscape.md)附具体时间和对应证据。`reference_copy_*` 仅记录研究时参考副本的字节数与摘要，平台画质和封装不同会产生不同哈希。它们不代表创作者的母版校验值。视频不随仓库提供。
