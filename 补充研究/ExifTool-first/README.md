# 先向 ExifTool 报告这一项

**建议只发[英文短稿](report.md)与[九个内存用例](burst56.t)。** 发前再查[维护者的讨论区](https://github.com/exiftool/exiftool/discussions/categories/4-bug-reports-feature-requests)和当前版本。现有记录无法排除更早的非公开反馈。没有发帖、申请合并或修改安装版。这里不带照片、原始照片头、个人字段和上游源码。

要复现，使用可信的 ExifTool 13.68 Perl 源码目录和 Perl 5。Windows 实际复核采用 PowerShell 7.7.0 和 Perl 5.40.5。在源码根目录运行下列命令，把路径改为本文件夹。第一条在原版退出码为 4，显示第 6、12、14、16 项不符。改动试验副本后退出码为 0。第二条输出 CSV，进度写入标准错误。脚本本身不写文件。

```powershell
perl -Ilib C:/checks/burst56.t
perl -Ilib C:/checks/sweep.pl
```

## 额外复核了哪些范围

[尼康 Z5II 的 d9 说明](https://onlinemanual.nikonimglib.com/z5II/zh-cn-prc/csmd_file_number_sequence_238.html)给出 0001 至 9999 的照片编号范围。[sweep.pl](sweep.pl)依次构造独立的小端 0100 记录，起始编号遍历这一区间，卡槽字段各用 1、2，起始类型各用 0、2。目录号固定 100，趟内序号固定 5。每条都是单独输入，无须相机，也不代表一个目录里实际放了 9999 张或机身能按该顺序拍摄。在四组后各插入两条空记录，检查上一条是否残留。

|13.68 读取器|非空记录|五项逐个正确|五项都缺失|其他读错或警告|空记录保持空|
|---|---:|---:|---:|---:|---:|
|[官方原版](stock.csv)|39,996|37,498|2,498|0|8/8|
|[试验副本](trial.csv)|39,996|39,996|0|0|8/8|

缺失只出现在起始类型 0 且编号为 8 的倍数。8、16、…、9992，两个卡槽各少 1249 次。类型 2 没有这类缺失。**这是完整枚举的条件范围，不能用于估算真实发生率。** 单张、真实连拍的起始编号和起始类型在相机上的分布并非本实验测量对象。两张真实样片的扩展名相同也未必有相同起始类型。

[13.68 的 Nikon.pm](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool/Nikon.pm#L12299-L12356)在偏移 4 的隐藏项 `BurstFlag` 未指定格式。二进制表[默认读一个字节](https://github.com/exiftool/exiftool/blob/a0eb57a5eb9f043bd67530fec6efece88931bb64/lib/Image/ExifTool.pm#L9953-L9959)。起始图号左移五位，加上低五位的类型码，最低一个字节就可能为零。其他高位仍然包含有效信息。试验仅在隔离副本的 `BurstFlag` 项增加 `Format => 'int32u',`，确认文件除此一行完全相同。此处未验证写回、所有布局或保留位语义。

- 原版 Nikon.pm SHA-256 为 `1f3c4fcfb4898e331a113bb8a6b320c93e727a6b9572cdb6a367e648c7eb28ce`，试验副本为 `a14b82ada5fbdd3a8aebf1dc3fb51a1645ec86d6a843379f8f70ca999cc080de`。
- `burst56.t` 为 `8a0b21d72789fcaa38c6ac77e64285effe68f9d5be389261b0d66adec0155869`，和 v0.2.0 中的一致。每个版本的 9 个输入共 18 个断言。另有 11 条的历史探针、273 条分支测试、13.68 全编号复核。不同测试复用输入，不得相加当成独立照片。
- 投稿复核样本采用 [raw.pixls.us 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF)。已按短稿命令复查整张原片的数值，无需附原片。五项字段分别是连拍起始卡槽、文件夹、图号、类型和本张序号。它们缺失会影响分组，不能解释自动对焦为何失准。

原创代码按 MIT 授权，原创研究文档、图表及数据汇编按 CC BY 4.0 授权。第三方材料保留各自条款。ExifTool 引用片段沿用上游授权。
