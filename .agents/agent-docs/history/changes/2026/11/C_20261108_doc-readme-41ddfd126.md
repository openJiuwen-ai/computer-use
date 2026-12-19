---
topics: ["window-observation", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/transparent-capture/owned-window-fixture/README.zh-CN.md"]
---

# [macOS] AppKit 真实透明窗口截图夹具

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

同一进程创建两个互不重叠的窗口。Control 是独立的不透明蓝色有标题窗口。Surface 是无边框、无阴影、alphaValue=1、isOpaque=false 的窗口，初始仅绘制透明内容。通过一个本地文件将同一 Surface 改为透明底加 48×48 点的实心品红色块，再改回全透明。每次切换重绘内容，保留进程、窗口对象、窗口编号和几何，且无需输入或改变焦点。实际显示和捕获结果由实机验证。

已在宿主用 Swift 6 编译为 arm64 macOS 26，完成 ad hoc 签名并验证解包后的签名及二进制摘要。未启动应用，未访问虚拟机或桌面。

原件涉及 隔离虚拟机启动、读取对照。

原件 `cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/transparent-capture/owned-window-fixture/README.zh-CN.md`。 内容摘要 `cc130cc426acceb3`。

[同月目录](INDEX.md)
