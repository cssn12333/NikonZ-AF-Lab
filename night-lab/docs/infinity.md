# ExifTool 打开未知标签后，为什么同一张照片的距离变了？

**能确认显示受读取选项影响。现在最稳妥的结论是向维护者核对显示规则。** ExifTool 明确实现了步数为零时显示 `Inf` 的分支，文档也说明这个步数标签默认隐藏。尚未找到明确规定普通距离标签应随 `-u` 改变显示的说明。单凭这个案例，不能认定软件读错了原始数值，也不能判定照片实际对焦在 26 公里或无穷远。

[中英文简报](../examples/infinity/README.md) · [英文复现草稿，未发送](../examples/infinity/report.md) · [Perl 最小用例](../examples/infinity/probe.pl) · [命令行矩阵](../examples/infinity/cli.csv) · [API 矩阵](../examples/infinity/api.csv) · [版本与散列](../examples/infinity/versions.csv)

## 一份公开原片即可复核

[raw.pixls.us 完整 NEF 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF)，在[归档清单](https://raw.pixls.us/json/getrepository.php?set=all)中标注 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。文件为 31,109,991 字节，整文件 SHA-256 为 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15`。样本已用于其他字段调查，此处重复读取只为隔离选项差异。

将有权使用的完整文件命名为 `6885.NEF`。在解开的原版 Perl 发行包根目录，用 PowerShell 7 运行。空配置参数用于排除个人配置影响。

~~~powershell
Get-FileHash -Algorithm SHA256 -LiteralPath 6885.NEF
perl exiftool -config '' -s3 -Nikon:FocusDistance 6885.NEF
perl exiftool -config '' -s3 -u -Nikon:FocusDistance 6885.NEF
perl exiftool -config '' -s3 -n -Nikon:FocusDistance 6885.NEF
perl exiftool -config '' -s3 -u -n -Nikon:FocusDistance 6885.NEF
~~~

四次依次得到 `26002 m`、`Inf`、`26002.1112170994`、`26002.1112170994`。以上最简命令在 13.68 验证。下面的跨版本检查额外打印组名、十进制 ID、解析版本及少量辅助字段。只出现一个 Nikon FocusDistance，ID 为 78，未发生同名字段替换。

| 原版 CPAN 发行包 | 默认 | `-u` | `-U` | `-n`、`-u -n` 和 `-U -n` |
|---|---|---|---|---:|
| 13.50 | 26002 m | Inf | Inf | 26002.1112170994 |
| 13.55 | 26002 m | Inf | Inf | 26002.1112170994 |
| 13.65 | 26002 m | Inf | Inf | 26002.1112170994 |
| 13.66 | 26002 m | Inf | Inf | 26002.1112170994 |
| 13.68 | 26002 m | Inf | Inf | 26002.1112170994 |

另三种选项组合在五版上也一致。`-api Unknown=1`、`-u -e`、`-u --FocusStepsFromInfinity` 均得到 `Inf`。后两种分别关闭合成标签、在输出中排除步数。即使表格里看不到步数，步数也可能已经参与了打印判断。

## 哪一步产生差异

1. [标签文档中问号的含义](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/TagNames.pod#L31-L36)与 [LensData0800 表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/TagNames.pod#L17230-L17236)相互对应。`FocusStepsFromInfinity?` 属于可选标签，`FocusDistance` 没有问号。问号本身也不能证明一种物理解释一定正确。
2. 这次运行中，[命令行开关](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/exiftool#L1308-L1312)把 API 的 Unknown 级别从 0 改为 1 或 2。[标签筛选](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9237-L9245)和[二进制块处理](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9985-L10009)在默认读取时跳过该辅助项。开启后，[偏移 0x58 的 RawConv](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5943-L5949)保存步数，这张照片为 0。
3. [偏移 0x4e 的 FocusDistance](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5925-L5935)从无符号整数 65535 经 RawConv 得到 255.99609375，即 Perl API 返回的 Raw。再按 `2^((Raw − 80)/12)` 换算成数值。PrintConv 在步数已定义且为零时输出 `Inf`，否则按米数取舍位数。[参数 -n](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/exiftool#L6110-L6123)关闭最后的打印转换，仍会进行前两步。

历史源码中，[12.64](https://github.com/exiftool/exiftool/blob/d35e9e26e0a8b443dae307f55d0a4a067d311a16/lib/Image/ExifTool/Nikon.pm#L5352-L5369)的打印判断参考宽度码，[12.65](https://github.com/exiftool/exiftool/blob/c5d5eae9fb6924ee859f4b62b5472e242cfb7662/lib/Image/ExifTool/Nikon.pm#L5483-L5508)已改为参考步数码，两个辅助字段当时都标为可选。这里只对读源码，未运行这两个旧版本。2026-12-13 检查了发行包文档、版本记录和可检索的上游议题，未找到专门解释跨选项显示差异的说明。无法据此断言以前无人讨论。

## 不用原片也能分开检验两个字段

把 [probe.pl](../examples/infinity/probe.pl) 放在发行包的 `exiftool` 旁，运行 `perl -Ilib probe.pl`。程序直接把四个合成的 108 字节块交给原版标签表。它们使用固定距离码 20480，换算结果恰为 1 m，固定位置码为 1234。每次新建解析对象，只改变表中两项。下表为五版一致的打印结果。

| 步数码 0x58 | 宽度码 0x4c | 默认 FocusDistance | 开启未知标签后 FocusDistance | 同时读到的 LensDriveEnd |
|---:|---:|---|---|---|
| 0 | 0 | 1.00 m | Inf | Inf |
| 0 | 8 | 1.00 m | Inf | No |
| 1 | 0 | 1.00 m | 1.00 m | Inf |
| 1 | 8 | 1.00 m | 1.00 m | No |

这说明在此表和这些输入下，距离显示跟随步数判断，驱动端点显示还受宽度影响。距离码不必是最大值也能触发差异。合成输入只用于程序分支测试，未验证真实镜头能产生这些组合。加上文件名运行 `perl -Ilib probe.pl 6885.NEF`，会先核验整文件散列，另做 6 次 API 读取。未修改 ExifTool 或样片。

## 如何保留结果

建议保存原版号、读取选项、标签组与 ID，将 `-n` 数值、步数和显示文本分列。步数缺失须与步数 0 分开。遇到 `Inf` 和有限数值并存时，给这条记录单独标记，在没有独立量距时暂不把它加入按真实米数计算的误差。现有证据不足以决定应统一显示数字、统一在内部读辅助项，还是保留差异并补充说明，因此没有改包或编写统一输出的补丁。

### 从本机五套发行包复算

在 `night-lab` 目录运行，只写入新建的输出目录。五份命令行入口取自各自的原版 CPAN 压缩包，使用与同包逐文件核对过的库。若本地用的是五套完整解包目录，去掉 `--scripts-dir` 即可。[脚本](../afnight/infinity.py)校验入口、主模块和 Nikon.pm 的 SHA-256，再做 45 次 CLI 读取、30 次真实输入 API 读取和 60 个合成对照。均不联网。

~~~powershell
python -B -m afnight.infinity --versions ../private/night/gallery/versions --scripts-dir ../private/night/infinity --sample ../private/night/shift/full/6885.NEF --out ../private/night/infinity/check-new
python -B -m unittest discover -s tests -p test_infinity.py -v
~~~
