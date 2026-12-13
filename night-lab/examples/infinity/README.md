# Nikon FocusDistance 与未知标签选项 · ExifTool reproduction

[English draft for maintainers](report.md) · [Perl probe](probe.pl) · [CLI](cli.csv) · [API](api.csv) · [Releases](versions.csv)

## 中文简报

同一份完整 NEF，默认显示 `26002 m`，加 `-u` 显示 `Inf`，两次加 `-n` 后都是 `26002.1112170994`。五个原版 ExifTool 版本都能复现。已定位到普通距离标签的打印转换依赖一个可选步数标签。未确认这种差异是否符合维护者意图，也没有独立物距证据。按读取选项分开记录，保留数值、显示和步数缺失状态。本包没有照片、软件副本或补丁，未向上游提交。

只做最小验证时，把 `probe.pl` 放到原版 Perl 发行包的 `exiftool` 旁，在该目录运行 `perl -Ilib probe.pl`。这会比较合成的标签块，无需照片。若另有下列完整文件，加文件名即可。命令不会联网或改写文件。

## English brief

With the same complete NEF, enabling `-u` changes a known tag from `26002 m` to `Inf`. Both reads give `26002.1112170994` with `-n`. The helper is opt-in and the formatter explicitly checks it. The intended display policy and physical focus distance remain unverified. The draft asks for clarification. No submission, patch or bundled media.

Place `probe.pl` beside the stock Perl entry point and run the first command for synthetic controls. The second additionally verifies and reads the sample. Both are offline and read-only.

~~~powershell
perl -Ilib probe.pl
perl -Ilib probe.pl 6885.NEF
~~~

[CC0 sample 6885](https://raw.pixls.us/getfile.php/6885/nice/Nikon%20-%20Z%20f%20-%2014bit%2014bit%20compressed%20%283%3A2%29.NEF) · 31,109,991 bytes · SHA-256 `83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15`

The CLI table has 45 rows. The API table has 30 file reads and 60 synthetic controls. Empty cells denote absent or excluded output. Repeated reads of the same file do not add independent samples. To check one release, the Perl probe and [four commands](report.md) are sufficient. For the optional Python runner, put `infinity.py` beside `probe.pl` and `versions.csv` or use the original project layout. Supply five unpacked directories named `Image-ExifTool-13.50`, `Image-ExifTool-13.55`, `Image-ExifTool-13.65`, `Image-ExifTool-13.66`, and `Image-ExifTool-13.68` under `versions`. Use a fresh output directory.

~~~powershell
python -B infinity.py --versions versions --sample 6885.NEF --out results
~~~
