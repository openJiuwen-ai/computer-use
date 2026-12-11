---
topics: ["input-routing"]
sources: ["cua-docs:cua-driver-coordinate-source-review-20261105.zh-CN.md"]
---

# cua-driver 的坐标点击与键盘路线源码核对（2026-11-05）

研发或验收记录。日期 2026-11-05 采用来源文件或批次日期。

cua-driver 的坐标 API 不是一条纯粹的鼠标路线。后台单击会先命中 AX 元素并尝试 AXPress 或 AXFocused；没有命中或语义派发不成功时，才进入定向鼠标。这能提升部分场景，但也意味着“传坐标”不能证明实际发过鼠标 down/up。

它把精确窗口置前、成为 key window、接收输入区分处理。这一点值得借鉴：WindowServer 的 front process 改变，不等于 AppKit 安装了正确的 first responder。对于全局 HID，它要求目标窗口确实聚焦后才派发。

原件涉及 源码范围与版本、关键结论、坐标链、点击派发链、焦点与前台恢复、键盘与宿主 / 服务进程。

原件 `cua-docs:cua-driver-coordinate-source-review-20261105.zh-CN.md`。 内容摘要 `707fcc5be252a3a7`。

[同月目录](INDEX.md)
