# 离线重建 46 张公开数据表

从本仓库已保存的实验输出重建 [NikonZ-AF-Data 首版](https://github.com/cssn12333/NikonZ-AF-Data/tree/5ed3225acc08cc8c3cf64f795d73f70c4f6163a8) 的 46 张 CSV 和 `catalog.csv`。数据行总数为 1,862，不计表头或目录。

脚本只用 Python 标准库，已在 Python 3.13.7 验证。保留完整 Lab 仓库即可离线运行，无需相机、原片、训练环境或 GitHub 账号。下面的命令都从 **Lab 仓库根目录** 运行。

## 三种用法

1. 仅在内存重建和检查。`-B` 用于禁写 Python 字节码。

   ```powershell
   python -B research/data-build/build.py
   ```

2. 将结果写入新目录，已有目录会拒绝覆盖。输出只有 `data/` 下 46 张表和 `catalog.csv`。字段释义见[数据目录](https://github.com/cssn12333/NikonZ-AF-Data/blob/5ed3225acc08cc8c3cf64f795d73f70c4f6163a8/TABLES.md)。

   ```powershell
   python -B research/data-build/build.py --out ../rebuilt-af-data
   ```

3. 与另一份 Data 仓库逐文件比较。这里假定两个仓库放在同级目录。如果使用[首版数据压缩包](https://github.com/cssn12333/NikonZ-AF-Data/archive/5ed3225acc08cc8c3cf64f795d73f70c4f6163a8.zip)，把参数改成解压后含 `catalog.csv` 的目录。可同时加 `--out`，比较通过后才会创建输出目录。

   ```powershell
   python -B research/data-build/build.py --against ../NikonZ-AF-Data
   ```

成功时退出码为 0，并显示 `PASS`。输出 CSV 使用 UTF-8 无 BOM、英文逗号和 LF 换行。`catalog.csv` 记录各表的行数、列数及 SHA-256，首版目录的 SHA-256 为 `3026bb9087005d4652facd0c4e688f2a20019e5f4cff75e0c1dc6f88b2becfd6`。如出现差异，先确认两份仓库的版本、文件换行和编码。`--against` 会列出缺失、有差异或多出的数据表，便于定位。

## 从哪些输入重建

| 代码 | 表数 | 来源和处理方式 |
|---|---:|---|
| [z8_tables.py](z8_tables.py) | 14 | [首轮 Z8 汇总](../../af-lab/examples/z8)及 [Z8 连拍结果](../../night-lab/examples/z8-confounds)。把配对计数按条件汇合，保留逐趟等权对照。另从 `z8-direction`、`z8_prediction` 和 `z8-policy` 选择方向、预测与复查指标。 |
| [z5ii_tables.py](z5ii_tables.py) | 4 | 用 [v1.1 两份压缩包](../../release)与 [row-ties](../../night-lab/examples/row-ties) 交叉核对并列计数。另汇总六个行余数、368 项频谱检验和画幅投影。 |
| [tool_tables.py](tool_tables.py) | 9 | 从[补充研究](../../补充研究)提取光学模型和解析器对照数据。NFView 的按框中位数来自[原报告的汇总行](../../补充研究/NFView-size/README.md)，文件数、框数和最大偏差再用逐文件表核对。 |
| [model_tables.py](model_tables.py) | 19 | 从[运动轨迹实验汇总](../../night-lab/examples/transfer)、[合成场景基线](../../af-lab/examples/sim)等已保存输出重算命中差值、筛选模型、转换分数并统一字段。 |
| [build.py](build.py) 与 [verify.py](verify.py) | — | 统一表头、写出目录、核对样本数及模型间差值，验证分母、概率分箱、薄透镜计算和发布哈希。 |

## 如何解释校验结果

通过校验表明这份 Lab 快照足以重建上述数据文件。部分表直接选取已发布的列与行，部分表从明细重新汇总。程序不会重新解码 NEF、拟合预测模型、运行上游软件或从行人轨迹重新仿真。复跑原实验所需的输入和工具见[实验复算说明](../../night-lab/docs/reproduce.md)。不同表可能使用同一批样本，不能把数据行相加当作独立样本量。
