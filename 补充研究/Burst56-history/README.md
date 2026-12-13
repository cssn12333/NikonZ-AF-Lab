# Nikon 0x0056 连拍字段从哪一版开始漏读

**ExifTool 13.51 引入五个连拍字段时，已经能复现五项一起缺失。** 从 13.51 到 13.68 的 18 个公开版本逐版实测，结果相同。其中 13.55（2026-04-07）、13.65、13.66、13.68 是[发布记录](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/Changes#L7-L291)标出的生产版。13.50 只有旧的组号，不能用它证明五项曾正常显示。

截至 2026-12-13（北京时间），本次仅比较原版 Perl 库对同一批内存合成数据的读取结果。未实测的 12.57 至 13.49 不作判断。没有对照片或软件做写入试验。

[另见 18 个原版与各自隔离副本的同输入对照](trial.md)，仅副本把连拍判断改为读取 32 位。
## 两次变化

| 版本 | 可复核的变化 |
|---|---|
| 12.55 → 12.56，2023-02-09 | [12.56 提交](https://github.com/exiftool/exiftool/commit/8a18aca6afdd6c868c58ffd8b172d6e7f046cfbc)的直接前版是 [12.55](https://github.com/exiftool/exiftool/blob/66d3e6f6e5e80b50e30b1e53b153176dea73ec15/lib/Image/ExifTool/Nikon.pm#L1868-L1878)。12.56 加入 [0x0056 入口](https://github.com/exiftool/exiftool/blob/8a18aca6afdd6c868c58ffd8b172d6e7f046cfbc/lib/Image/ExifTool/Nikon.pm#L1887-L1894)，注释指向 Z9。在[子表](https://github.com/exiftool/exiftool/blob/8a18aca6afdd6c868c58ffd8b172d6e7f046cfbc/lib/Image/ExifTool/Nikon.pm#L10513-L10526)偏移 4 处读 16 位无符号整数 `BurstGroupID`。注释把同一连拍的值视为相同，并以零表示单张。 |
| 13.50 → 13.51，2026-02-19 | [13.50](https://github.com/exiftool/exiftool/blob/e9609a9bcc0d32bd252a709a562fb822d6dd86f7/lib/Image/ExifTool/Nikon.pm#L12085-L12104)仍读 16 位组号。[13.51 提交及变更记录](https://github.com/exiftool/exiftool/commit/ff3e94fc4a06b04705cb5f9ccc15c26a0bd7047e)明确将原组号拆开。[新表](https://github.com/exiftool/exiftool/blob/ff3e94fc4a06b04705cb5f9ccc15c26a0bd7047e/lib/Image/ExifTool/Nikon.pm#L12086-L12150)同时引入隐藏值 `BurstFlag`。只有它非零才输出起始卡槽、文件夹、图号、类型以及趟内序号。 |

12.56 入口标注的 [参考 28](https://github.com/exiftool/exiftool/blob/8a18aca6afdd6c868c58ffd8b172d6e7f046cfbc/lib/Image/ExifTool/Nikon.pm#L42)对应 Warren Hatch，[当时的发布记录](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/Changes#L1743-L1752)也为尼康标签解码致谢。旧注释说明了区分单张和连拍的用途。新表引用[旧论坛 17835](https://exiftool.org/forum/index.php?topic=17835.0)和 [DPReview 的 Z9 文件结构讨论](https://www.dpreview.com/forums/threads/nc_fllst-dat-for-the-z9-figured-out-what-its-for-and-deciphered-it.4757978/)。本次未核实两篇原帖全文。发布记录只明确了拆分，无法确认作者为何没写判断所用的位宽，也不能据此主张首次发现。

## 为什么有时五项都空

在 [13.51 的共用表属性](https://github.com/exiftool/exiftool/blob/ff3e94fc4a06b04705cb5f9ccc15c26a0bd7047e/lib/Image/ExifTool/Nikon.pm#L1745-L1751)、子表和 `BurstFlag` 中都没有为这次读取另设格式。[二进制解析器](https://github.com/exiftool/exiftool/blob/ff3e94fc4a06b04705cb5f9ccc15c26a0bd7047e/lib/Image/ExifTool.pm#L9831-L9837)默认用 `int8u`，[没有单项格式时](https://github.com/exiftool/exiftool/blob/ff3e94fc4a06b04705cb5f9ccc15c26a0bd7047e/lib/Image/ExifTool.pm#L9896-L9909)只读一个字节。起始信息的四个子项却各自从偏移 4 的 32 位值取位，趟内序号还在另一处偏移 8。[13.68 表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12299-L12363)仍用同一条件。

对本次小端 `0100` 布局，按新表的位掩码，起始图号 I 占第 5 至 18 位，起始类型 T 占最低 5 位（从零编号）。于是有

~~~text
旧版 16 位组号     = 32 × (I mod 2048) + T
新版判断用的首字节 = 32 × (I mod 8)    + T
~~~

例如 JPG 起始、I 为 8 时，四字节是 `00 01 20 03`，组号为 256，新版只拿开头的 00 判断。即使趟内序号是 5，也不会输出五项。仅将起始类型换为 NEF 的代码 2，首字节变成 02，五项都回来。这里 JPG 和 NEF 仅表示**起始类型码**，全部输入容器都是合成 TIFF。

## 实测结果

[逐版记录 versions.csv](versions.csv)列出 21 个版本的返回值、版本提交、来源及 SHA-256。下表抽取部分条件，`—` 表示组号和五个新字段均不存在，`0` 是存在的数值。五项按卡槽 / 文件夹 / 起始号 / 类型码 / 趟内序号排列。

| 合成记录 | 12.55 | 12.56 和 13.50 旧组号 | 13.51 至 13.68 五项 |
|---|---:|---:|---|
| 起始值、序号均为零 | — | 0 | — |
| JPG 7 | — | 224 | 1 / 100 / 7 / 0 / 5 |
| JPG 8 | — | 256 | — |
| JPG 9 | — | 288 | 1 / 100 / 9 / 0 / 5 |
| NEF 8 | — | 258 | 1 / 100 / 8 / 2 / 5 |
| JPG 2048 | — | 0 | — |
| JPG 2055 | — | 224 | 1 / 100 / 2055 / 0 / 5 |

最后两例是新增的合成对照。7 和 2055 相差 2048，旧组号相同。2048 有非零起始信息和序号，旧组号却与空记录相同。因此在这套布局上，**仅凭旧组号无法唯一还原起始编号，也不能把零当作单拍证据**。这不说明早年相机实际使用同一布局。没有据此推算相机故障、实际漏报比例或其他文件格式的行为。

## 不需要照片的独立复核

本次为 Windows x64、PowerShell 7.7.0、Perl 5.40.5。选取表中相应 `archive_url` 的官方源码包，核对散列，在独立目录使用其原版 `lib`。本次五个生产版用 MetaCPAN 的分发包，其他用官方 GitHub 版本标签。GitHub 重新压缩会影响归档散列，可另核对提交、`lib/Image/ExifTool.pm` 和 `lib/Image/ExifTool/Nikon.pm` 的原始字节。每版都核验了实际加载的模块路径和版本。均使用 `ImageInfo` 和 `PrintConv => 0`，关闭用户配置文件，未应用补丁。

在所选源码根目录运行以下 PowerShell 7 片段，将第一行改为对应版本。无需安装 ExifTool 或下载任何相机样张。输出首列为案例，其后是旧组号和五项，缺项显示 `-`。

~~~powershell
$v = '13.51'
$lib = (Resolve-Path -LiteralPath ./lib).Path
@'
use strict;
use warnings;
BEGIN { $Image::ExifTool::configFile = '' }
use Image::ExifTool;
die "wrong version" unless $Image::ExifTool::VERSION eq shift;
my $et = Image::ExifTool->new;
$et->Options(PrintConv => 0);
my @keys = qw(BurstGroupID BurstStartSlotNumber BurstStartFolderNumber
              BurstStartImageNumber BurstStartImageType BurstShotNumber);
my $ii = pack 'a2vV', 'II', 42, 8;
my $base = $ii . pack('v(vvVV)3V', 3, 271,2,18,50, 272,2,11,68, 34665,4,1,80, 0)
    . "NIKON CORPORATION\0NIKON Z5_2\0\0"
    . pack('vvvVVV', 1, 37500,7,52,98, 0) . "Nikon\0\x02\x11\0\0" . $ii
    . pack('vvvVVV', 1, 86,7,16,26, 0) . '0100';
for my $c (['empty',0,0,0], ['jpg7',0x032000e0,5,1], ['jpg8',0x03200100,5,1],
           ['jpg9',0x03200120,5,1], ['nef8',0x03200102,5,1], ['jpg272',0x03202200,1,0],
           ['jpg616',0x03204d00,5,1], ['jpg8b',0x23200100,7,1], ['empty2',0,0,1],
           ['jpg2048',0x03210000,5,1], ['jpg2055',0x032100e0,5,1]) {
    my ($label,@v) = @$c;
    my $buf = $base . pack('V3', @v);
    my $d = $et->ImageInfo(\$buf);
    die $label if $d->{Error} || $d->{Warning} || $d->{FileType} ne 'TIFF';
    print join("\t", $label, map { defined $d->{$_} ? $d->{$_} : '-' } @keys), "\n";
}
'@ | perl "-I$lib" - $v
~~~

### 复核口径

- 短例共 11 条，每条 150 字节。前 9 条与 `Nikon-Burst56-Reproducer-v1.zip` 内 `burst56/burst56.t` 生成的输入逐字节一致。`jpg8b` 是卡槽 2，`empty2` 仅末尾标记不同。11 条依次直接拼接的 SHA-256 为 `5fb03258dca697f5e253386f783366867a3346cf044292fb53de352a234e97c2`。所有版本读这 11 条均未报 Error 或 Warning。
- 对已定义五项的 18 个版本，另运行原测试（在源码根目录可用 `perl -Ilib ./burst56.t`，脚本路径按位置调整），脚本 SHA-256 为 `8a0b21d72789fcaa38c6ac77e64285effe68f9d5be389261b0d66adec0155869`。每条分别检查是否有解析警告或错误、五项是否符合预期。每版 18 个断言中仅第 6、12、14、16 失败，对应 JPG 8、272、616、8（卡槽 2），进程返回 4。旧版没有五项定义，CSV 中对应测试列留空。
- CSV 的 `production` 为 1 表示发布记录明确标为生产版。`table_sha256` 取 `Nikon.pm` 原文件，从 `%Image::ExifTool::Nikon::MakerNotes0x56 = (` 开始，至该定义结尾单独一行的 `);` 为止，不含末尾换行。13.51 至 13.68 之间，`Nikon.pm` 整文件有 5 种散列，子表只有 1 种。各版运行结果均由本版读取所得。
