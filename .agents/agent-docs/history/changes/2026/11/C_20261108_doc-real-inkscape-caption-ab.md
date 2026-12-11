---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d11-010-image-coordinate-hints/real-inkscape-caption-ab.zh-CN.md"]
---

# D11-010 真机双图坐标提示对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

复用原任务 412 字节 SVG 和 Inkscape 1.4.4。新开专用 profile、工作副本和空 outputs，用同一独立进程运行基线与候选。原任务 e13 的 Escape、super+shift+s、显式主窗口 view='image' 保持在一次工具调用。两条采图都应保留 750×610 的 chooser 和包含该窗的 1220×748 主窗口合成图。当前对照只需要另存为界面，布尔运算和保存不进入这次测量。冻结输入与脚本密封清单 实际 e13 原因取证

获得 Worker01 独占租约后，将宿主 worker01-stage/d11-010-captions-001 完整复制到新客体目录 [本机路径]，带上空 work/outputs，权限 0700。宿主和客体均核对密封清单。两版均须为已准备好的独立精确运行树，使用相同的签名驱动 e4248069a9a1f7e7c7d21a6c88dcfd409471ee0e48fa65db2378e62de8532417。在客体执行并替换候选变量为完整源码 SHA。

## 机制与选择

宿主可以先执行 python3 -B inkscape_caption_ab.py --help、swiftc -typecheck inkscape_caption_owned.swift、zsh -n run-owned-inkscape-caption-ab.sh。已经以 e13 的实际公开输出和原生归档核对了基线解析，判定为两处相同窗口点位提示，req389/401 均由 PID58911、CG4147 采集，原生鼠标和全局派发为零。宿主没有启动应用或访问客体。离线核对

原件 `cua-docs:evidence/replay-200-20261108/catalog/d11-010-image-coordinate-hints/real-inkscape-caption-ab.zh-CN.md`。 内容摘要 `2c7aea414eeadab9`。

[同月目录](INDEX.md)
