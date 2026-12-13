# Sift v0.15.2 怎样处理 Z5II 的高度裁切

**两张实际的 16:9 原片都记录了 J12，均未记录 M12。** 按 Sift 这版源码计算，J12 在 6048×3400 输出上的纵坐标为 2433.63。如果仅把同一套格点作为 FX 画布坐标、上下各裁 316 像素，则为 2570，差 136.37 像素。两者使用相同的点距和输入，差异来自是否在高度变小但宽度未变时采用裁切。M12 只在 1:1 的 7740 实读到。

[12 行中心与完整边框对照](../examples/sift/cases.csv) · [5 个回归测试](../tests/test_sift.py) · [原片尺寸核验](geometry.md) · [单点实读](lattice.md)

## 核查范围

核对 [kinyokun/sift v0.15.2](https://github.com/kinyokun/sift/tree/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5)，固定提交 `bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5`。[工作区清单](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/Cargo.toml#L5-L8)声明 GPL-3.0-or-later，[项目说明](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/README.en.md#L340-L346)另列尼康 SDK 条款。这里只读公开源码并独立做算术复核，未复制程序、调用 SDK 或实际运行 Sift 与 NX Studio。结果采用图像边界为零的连续像素坐标，假定方向 1、图像无额外裁剪或编辑，忽略 Rust 单精度的末位舍入。

[位图和直接坐标路径](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/crates/sift-core/src/af/nikon.rs#L201-L324)先按机型区分同为 `0402` 的 Z5II 和 Z50II。Z5II 位图为 23×13。若 AF 图像宽高缺失，使用 6048×4032。优先读取 MakerNote 0x0045 的输出尺寸，缺失时尝试 Exif 输出尺寸。裁切分支仅在输出宽度至少 16 并小于 AF 宽度的 98% 时进入，使用居中裁切后的宽高。否则以 AF 全宽、全高归一化。

[AF 解析器](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/crates/sift-core/src/af/mod.rs#L40-L91)把中心转换为左上角和宽高，裁到单位画布后丢弃空框，再应用方向变换。桌面 [Overlay](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/src/components/Overlay.tsx#L262-L274)按显示宽高还原边框，屏幕上的最小边长为 [14](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/src/components/Overlay.tsx#L57)，小框可能放大。这里报告的是按原始输出像素换算的边界，不能直接当作截图中的线宽或屏幕坐标。

## 自动区域的实际输入

沿用 [11 个 CC0 夹具](../../af-lab/examples/z5/fixtures.json)和 [0x0045 实读值](../examples/geometry/photos.csv)。测试重算各块摘要、方向、直接坐标标志、偏移 62–73 和活动位。所有样本的上述几何字段均为零。按[源码使用的步长](https://github.com/kinyokun/sift/blob/bcb3ebc7eaa1601fd8058eb09cd93b96185fa8a5/crates/sift-core/src/af/nikon.rs#L6-L11)，对零基行 r 和列 c 计算全画幅中心。框边长在该坐标系为 208 像素。

```text
X = 3024 + 260 × (c − 11)
Y = 2016 + 290 × (r − 6)
```

- **7736、7741 的 J12**。两张均为 16:9，J12 的 FX 中心为 (3024, 2886)。输出宽度未变，代码路径使纵坐标乘以 3400/4032，并使框高从 208 变成约 175.40。若保留像素尺度并居中裁切，高度仍为 208。
- **7740 的 M12**。1:1 宽度为 4032，触发居中裁切，横坐标减 1008。两种算法得到相同中心，完整边框都在画内。这个结果可与[先前三种工具的投影](../../af-lab/docs/z5-metadata.md)并列复核，无需指定某个软件为真值。

| 实读点与算法 | 中心 (x, y) | 完整边框 (左, 上, 右, 下) |
| --- | --- | --- |
| J12，Sift 源码公式 | (3024, 2433.63) | (2920, 2345.93, 3128, 2521.33) |
| J12，假设上下居中裁切 | (3024, 2570) | (2920, 2466, 3128, 2674) |
| M12，1:1 两种计算 | (2016, 3756) | (1912, 3652, 2120, 3860) |

两张 16:9 图共有 55 条置位记录，集中在 G、H、I、J 四行，各有 13、14、14、14 条。相对于上下居中裁切，源码公式使四行中心分别上移 0、45.46、90.91、136.37 像素。两种计算的所有这些框都落在画内。仅统计有无越界无法区分二者。

**构造的边缘控制。** 假设另有一张 16:9 样本记录 M12，源码公式会给中心 (3024, 3167.26)，上、下沿为 3079.56、3254.96，完整可见。居中裁切假设则给中心 (3024, 3440)，上、下沿为 3336、3544，中心已经出界，但仍有高 64 像素的部分可见。后一框裁到画布后，显示中心为 (3024, 3368)。这些数值只用于测试，不计入原片观测。

## 单点路径

直接坐标标志为 1 且横纵坐标均大于零时，Sift 优先使用实际记录的中心和宽高，再经过同一个裁切判断。没有经过 260、290 的网格计算。缺少宽高时另有默认小框逻辑。这两张 [Optyczne](https://www.optyczne.pl/513.10-Test_aparatu-Nikon_Z5_II.html) 的 JPEG 头中均未读到 0x0045，Exif 输出尺寸和 AF 图像尺寸同为 6048×4032。两个实读框都是 293×316。

| 实读样本 | 中心 (x, y) | 完整边框 (左, 上, 右, 下) |
| --- | --- | --- |
| OP-01 | (2762, 2016) | (2615.5, 1858, 2908.5, 2174) |
| OP-41 | (2762, 1448) | (2615.5, 1290, 2908.5, 1606) |

若只把 OP-41 的输出高度改为 3400、AF 坐标系仍为 6048×4032，则两种公式分别给出 y = 1221.03 和 1132。这个输入也是构造的。现有 FX 单点样本无法说明机身在真实 16:9 单点拍摄时是否沿用 FX 坐标系。最有价值的新样本是同一非中心目标、固定机位各拍 FX 和 16:9，记录 AFImageWidth、AFImageHeight、直接坐标及同一原片的机内回放图像边界。

## 复算

在 `night-lab` 目录运行。算术测试只用标准库。实读位图测试还使用相邻的 `af-lab` 夹具，若缺失会明确跳过。用例表的 `synthetic_height_only` 只指构造输入。中心列为未截断的数值，`visible_*` 是裁到画布后的边界。

```powershell
python -m unittest discover -s tests -p test_sift.py -v
```
