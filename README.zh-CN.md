# Recover Anything

[English](README.md)

**误删的照片可能还在。你可以用一条命令安全地找回它们，也可以请 AI 助手帮忙。**

![左侧是拼接错误后只显示部分画面的照片，右侧是重组后的照片](docs/before-after.jpg)

误删了相机里的照片？格式化了错误的 SD 卡？还是系统提示需要格式化？Recover Anything 以只读方式读取存储卡。它会尽可能找回照片、视频和文档，并尝试重组分散存放的照片。即使卡已经格式化，工具也可能找回原文件名。它会检查文件，整理保存，并生成一份易读的报告。

工具使用纯 Python，无运行时依赖。也可以让 Claude Code 或 Codex 协助恢复。

## 快速开始

```bash
pipx install recover-anything

recover-anything devices                                   # which disk is the card?
sudo recover-anything triage /dev/rdisk4                   # honest odds, and what not to do
sudo recover-anything recover /dev/rdisk4 -o ~/Desktop/Recovered
```

先用第一条 Recover Anything 命令确认存储卡的设备路径。示例中的设备名要换成你自己的。Linux 上常见的是 `/dev/sdb` 或 `/dev/mmcblk0`。Windows 上可在管理员终端中使用 `\\.\PhysicalDrive2` 这样的路径。直接读取存储卡需要管理员权限，恢复出的文件会交回给你的普通用户。你也可以把磁盘镜像作为输入。

恢复出的文件会按月份整理。报告可以在浏览器里打开。

<img src="docs/report.jpg" alt="示例报告显示恢复了 60 张照片，全部保留原名，其中 20 张由碎片重组" width="100%">

### 也可以请 AI 助手操作

```bash
recover-anything install-skill      # installs the skill for Claude Code and Codex
```

然后可以问：“我不小心格式化了相机的 SD 卡。你能帮我找回照片吗？” [恢复技能](skills/recover-anything/SKILL.md)会提醒助手：

- 立即停止使用存储卡。
- 别运行修复工具。
- 先制作卡的镜像。
- 把恢复出的文件保存到其他磁盘。
- 如实说明恢复的可能性。

## 测试结果

[查看英文 README 中的测试结果和复现说明](README.md#results)。

## 恢复的局限

- 已被新数据覆盖的内容无法找回。
- 内置 SSD 启用 TRIM 后、现代手机上或加密卷里的已删除文件，通常已经被清除或无法读取。`triage` 会提示这类情况。可以用 `hunt` 查找其他位置的副本。
- 视频重组支持使用 H.264 或 HEVC 的 MP4、MOV、M4V 和 3GP，也支持 MKV、WebM、TS、MTS 和 Motion-JPEG AVI。整个簇都落在同一个大视频帧内时，无法单独验证这个簇。如果这样的簇证据不足，或者紧挨着重组视频的跳接处，工具会保存视频，但标为“未完全确认”，不算已恢复。分片 HEIC 照片也有类似限制。使用小簇的卡上，多数分片视频会被这样标记，即使保存出的文件可能完全正确。
- 渐进式 JPEG（相机很少用，聊天软件和网页上常见）无法在这里解码。已删除的这类照片会保存并标为待检查，也不会被重组。没有内嵌预览图的已删除照片也会标为待检查，因为无法证明每一块都属于它。
- 重组需要存储卡当前的文件系统布局。以前用不同设置格式化时留下的文件，只有完整连续地保存时才能找回。
- 有些格式无法验证内容，例如 RAW 传感器数据、WAV、AMR、M4A、BMP、旧版 Office 文件、MOD、MPG，以及使用不支持的编解码器的视频。工具会保存并标记这些已删除文件。当前的视频检查支持 H.264、HEVC 和 Motion-JPEG，以及 MKV 和 WebM 中的 VP8、VP9 和 AV1。
- APFS 和 ext4 可以扫描文件内容，目前还无法恢复原文件名。NTFS 上新文件可能很快占用旧记录，越早停用磁盘就越可能找回原名。工具无法读取由 Windows 压缩或加密的文件。
- 完整逐块检查的速度约为每个 CPU 核心 1.5 MB/s，会用上所有核心。已删除或重组的照片默认完整检查。卡上现存的照片总量超过 8 GB 时，会做结构检查和随机抽查。这些现存照片只有加上 `--include-live` 才会被复制。`--deep` 完整检查所有照片。`--fast` 跳过完整检查，并把已删除的照片标为待检查。
