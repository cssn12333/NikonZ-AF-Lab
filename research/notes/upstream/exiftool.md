# ExifTool 两项报告的投稿前复核

> [研究记录索引](../README.md) · 本文记录 2026-12-13 的核查结果和拟议问题。涉及版本、讨论和反馈渠道的说法均以核查当日为准。另见 [13.51 至 13.68 版实际回归测试](../../../补充研究/Burst56-history/README.md)及[起始编号枚举](../../../补充研究/ExifTool-first/README.md)。

2026-12-13。以下判断限于当时查到的公开文本和已有试验记录。

**优先准备连拍五字段漏报。** 官方发布版与公开主分支均可定位到已测的 13.68，相关代码未见修正。距离显示适合另问设计意图。现有检索没有找到可以核实为同一症状的公开报告，仍有旧论坛正文读不到，不能据此声称首次发现。

## 版本和代码证据

- [官网版本文件](https://exiftool.org/ver.txt)直接返回 13.68。[MetaCPAN 最新发行元数据](https://fastapi.metacpan.org/v1/release/Image-ExifTool)给出 [Image-ExifTool-13.68](https://metacpan.org/release/EXIFTOOL/Image-ExifTool-13.68)，时间为 2026-12-10T21:41:13，发行压缩包 SHA-256 为 `5924f8d1c12f1ac2327eaa0fc59516506d3ae14fdaf5e691b025a0946c2453ef`，与本地试验记录相同。个别搜索快照仍显示 13.66 或 13.67，按直接取得的[固定版历史](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/Changes#L7-L18)和上述实时资料核对。
- [分支清单](https://api.github.com/repos/exiftool/exiftool/branches?per_page=100)这时仅列 master。[其 HEAD](https://api.github.com/repos/exiftool/exiftool/commits/master)和 [13.68 标签](https://api.github.com/repos/exiftool/exiftool/tags?per_page=5)同指 [a0eb57a5eb9f043bd67530fec6efece88931bb64](https://github.com/exiftool/exiftool/commit/a0eb57a5eb9f043bd67530fec6efece88931bb64)。直接取该提交的两份源码文本，Nikon.pm 和 ExifTool.pm 的 SHA-256 分别为 `1f3c4fcfb4898e331a113bb8a6b320c93e727a6b9572cdb6a367e648c7eb28ce`、`3d8f2f0ff0f8f5e8a3e928ee62deb5e936a5f9679e9061cd57f7b77d2c82cbd5`，与原版试验清单相同。这是源码和现有试验的对应，未声称检查了维护者未发布的修改。
- 封存的连拍英文稿指向 [3d7a053…](https://github.com/exiftool/exiftool/commit/3d7a0538324e9b04aa8930201b007009491321d2)，该提交对应 13.64。本次直接取 13.64 的 Nikon.pm 与 13.68 散列一致，原引用能支持所述片段。若另写投稿，统一换用下列 13.68 固定链接，减少版本疑问。

### 连拍

[13.50 源码](https://github.com/exiftool/exiftool/blob/13.50/lib/Image/ExifTool/Nikon.pm#L12096-L12100)在此处给的是 BurstGroupID。[13.51 记录](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/Changes#L278-L285)说将其拆开，[该版源码](https://github.com/exiftool/exiftool/blob/13.51/lib/Image/ExifTool/Nikon.pm#L12097-L12126)已有未指定宽度的 BurstFlag。此处只比较源码，不能把没定义新字段的版本计作复现失败。

13.68 的 [0x0056 读取表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12299-L12356)仍以偏移 4 的 BurstFlag 决定后面五项是否输出。[共用属性](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L1746-L1752)未指明默认格式，[二进制读取器](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9953-L9959)默认取单字节。已测 0100 小端布局下，起始号占从第 5 位起的若干位，类型码占低 5 位。JPEG 起始码为 0，起始号为 8 的倍数时最低字节为 0，完整四字节仍可非零。此时起始卡槽、目录、图号、类型与趟内序号可能一起不输出。不要用 NEF 容器扩展名推断起始类型，也不能据此报出真实发生率。

### 距离显示

13.68 的 [LensData0800 表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L5925-L5949)仍让 0x4e FocusDistance 的打印转换读取 0x58 FocusStepsFromInfinity 的结果。后者标记 Unknown。[字段表](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/TagNames.pod#L17229-L17236)及[问号约定](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/TagNames.pod#L31-L36)说明这类字段需要启用未知标签。已存在步数且值为 0 时显示 Inf 是明确分支。需向维护者确认的是普通标签的打印结果是否应该随未知标签的读取选项变化。不能由此判断真实物距、镜头校准或标签数值出错。

## 有没有相同的问题

- 检索固定版 Changes 和官网公开检索结果。连拍表内明确致谢 [论坛主题 17835](https://exiftool.org/forum/index.php?topic=17835.0)及 [DPReview 的 Z9 文件结构讨论](https://www.dpreview.com/forums/threads/nc_fllst-dat-for-the-z9-figured-out-what-its-for-and-deciphered-it.4757978/)。这说明字段解码有前人工作。未能核对两个帖子的完整正文，无法排除前人已提过同一低字节问题。投稿可直接鸣谢已有解码工作的线索，限定本次陈述为可复现的读出边界。
- GitHub Issues 与 PR 使用仓库范围内标题、正文、评论检索。[起始图号](https://api.github.com/search/issues?q=repo%3Aexiftool%2Fexiftool%20in%3Atitle%2Cbody%2Ccomments%20BurstStartImageNumber&per_page=35)、[其余三个起始字段和表名](https://api.github.com/search/issues?q=repo%3Aexiftool%2Fexiftool%20in%3Atitle%2Cbody%2Ccomments%20%22BurstStartFolderNumber%22%20OR%20%22BurstStartImageType%22%20OR%20%22BurstStartSlotNumber%22%20OR%20%22MakerNotes0x56%22&per_page=35)、[Nikon 加 burst](https://api.github.com/search/issues?q=repo%3Aexiftool%2Fexiftool%20in%3Atitle%2Cbody%2Ccomments%20Nikon%20burst&per_page=35)、[Nikon 加 focus distance](https://api.github.com/search/issues?q=repo%3Aexiftool%2Fexiftool%20in%3Atitle%2Cbody%2Ccomments%20Nikon%20%22focus%20distance%22&per_page=35)均返回 0。[BurstShotNumber、BurstFlag、FocusStepsFromInfinity、FocusDistance 和 BurstGroupID 合并检索](https://api.github.com/search/issues?q=repo%3Aexiftool%2Fexiftool%20in%3Atitle%2Cbody%2Ccomments%20%22BurstShotNumber%22%20OR%20%22BurstFlag%22%20OR%20%22FocusStepsFromInfinity%22%20OR%20%22FocusDistance%22%20OR%20%22BurstGroupID%22&per_page=50)仅返回 [Canon PR 488](https://github.com/exiftool/exiftool/pull/488)，同名字段，机型与布局不同。个别单词拆查触发限流，以上只列成功返回且 incomplete_results 为 false 的查询。
- GitHub Discussions 分别按 [burst](https://github.com/exiftool/exiftool/discussions?discussions_q=burst)、[FocusDistance](https://github.com/exiftool/exiftool/discussions?discussions_q=FocusDistance)、[Nikon](https://github.com/exiftool/exiftool/discussions?discussions_q=Nikon) 检索。前者返回 Sony 和文件命名话题，第二个无结果，第三个是 [Z8 对焦模式讨论 457](https://github.com/exiftool/exiftool/discussions/457)。另查 [SourceForge](https://sourceforge.net/p/exiftool/discussion/) 的 General、Application、Developers 当前可见标题和外部索引，未定位到对应复现。[CPAN RT](https://rt.cpan.org/Public/Dist/Display.html?Name=Image-ExifTool)这次返回空响应，不能算作已搜完。搜索可能漏掉不同措辞、评论、旧帖、未收录内容。

## 准备投到哪里

[旧论坛入口](https://exiftool.org/forum/index.php)和旧置顶帖目前直接打开均显示停用公告，指向 GitHub 和 SourceForge。[官网 Contact Me](https://exiftool.org/#contact)现在请问题和建议优先放到 GitHub Discussions。[资源栏](https://exiftool.org/#links)另列 GitHub Issues 和 CPAN RT，旧论坛是首选的文字已在 HTML 注释内。未见强制唯一渠道的说明。

1. 连拍先选 [4. Bug Reports / Feature Requests](https://github.com/exiftool/exiftool/discussions/categories/4-bug-reports-feature-requests)。若已有相同报告，补充证据即可，勿同步重复建 GitHub Issue、论坛帖和工单。可用题名 `Nikon 0x0056 burst fields missing when the packed start word has a zero low byte`。
2. 距离问题单独在 [1. The “exiftool” Application](https://github.com/exiftool/exiftool/discussions/categories/1-the-exiftool-application) 询问显示约定。题名可用 `Should -u change Nikon FocusDistance formatting when FocusStepsFromInfinity is zero?`。先不提修改读取或写入行为的补丁。
3. [Phil Harvey 的旧置顶说明](https://exiftool.org/forum/index.php?topic=6.0)按公开检索留存版，最后编辑于 2025-03-28。先确认当下版本仍可复现，附系统和 Windows 所用 shell、`exiftool -ver` 实际输出、具体命令或最小 API 脚本、控制台原输出。若从另一软件发现，要先脱离该软件在命令行复现。小样本文件有帮助，未见强制上传整套原片的要求。这是旧论坛的复现建议，不应说成目前 GitHub 的硬性模板。

## 对已有材料的最小补充

- 连拍优先用已有 `burst56.t`。它在内存构造 9 个 TIFF，做 18 项断言。按已有记录，13.55、13.65、13.66、13.68 原版失败 6、12、14、16，分别只加一行格式声明后全过。用 `perl -Ilib 路径/burst56.t` 的原版输出说明丢失，另列单行试验副本结果。若只给命令行用户，提供 7、8、9 三个无照片内容的合成 JPEG，预期起始图号各为 7、8、9 且序号都为 5，原版仅中间样本丢字段。另备 273 个合成例中 22 个恢复、250 个已正确的保持、1 个空白保持。13.68 自带 116 个测试文件、612 项测试与新增回归分开写，未验证写回路径。5 份完整文件包括 1 对同次 JPEG 与 NEF，不能说是 5 次独立拍摄。原始照片不随首帖上传。保留单行修改的试验性质，补丁上下文按[上游许可](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/README#L159-L164)另核。
- 距离问题沿用 6885 的同一份 CC0 样本，用 `-Nikon:FocusDistance` 单标签依次比较默认、`-u`、`-n`、`-u -n`。已有记录依次为 26002 m、Inf、26002.1112170994、26002.1112170994。同选项 API 与命令行相符。数字是读取结果，不能把 26 公里当作真实物距。无照片的 `probe.pl` 可独立演示格式分支，不能代替该整片记录。首帖用[档案编号 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF)和完整文件 SHA-256 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15` 让维护者自行取证即可。
- 发出前再看版本和分支，保留现有试验记录。若只有开发分支出现修订，改说“13.68 可复现，开发分支已有候选修订，尚未在新版本复测”。若维护者已在正式版本中修正并有独立重测，改说“旧版本复现，所测新版在这些样本上已不再出现”，列出准确标签、提交和复测范围。若维护者明确属于选项设计，改为文档澄清问题。不要将源码有改动自动等同全部机型、所有读写路径均已修复。
