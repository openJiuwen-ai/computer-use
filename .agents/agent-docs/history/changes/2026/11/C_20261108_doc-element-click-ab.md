---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-060-expert-popup-live/element-click-ab.zh-CN.md"]
---

# D13-060 签名基线和候选实机对照

研发或验收记录。日期 2026-11-08 采用来源标明的日期。

只在 Worker01 正式释放并交接后启动。两臂串行，固定 Wireshark 4.6.9、原 876 字节抓包 SHA-256 ccf9941cf89a51ff3abd05405826f48a0d094c1b3a994712099d54a7fbc126ba、同一私有 profile 和同一事件链。基线 b4bbcfaa… 的 5fa79 签名驱动来自 79450b0，其 macOS 源码与 b4 完全一致。候选只包含该原生机制变更，签名驱动为 81a2989…。两臂的实际启动均强制关闭全局输入。 候选封存 · 只传文件的 Worker01 回执

以正式交接的前台、保护窗口、Wireshark 进程和 HID 为基线。在唯一自有实验目录启动私有 Wireshark，使用本轮工作副本和精确 argv。保留自有 PID、进程 birth、主窗 CG。验证独立主窗实际 7 条全显示。整个对照若无外部输入，输入后和清理后的 HID 计数须一致；SDK 自己的定向虚拟事件在原生日志另计。

## 验证及边界

两臂先后在同一私有 Wireshark PID 4930、主窗 CG8428 完成。候选单次元素调用与基线坐标正对照的独立结果截图逐字节相同，均仅显示第 5 帧。 独立对照

b4 元素 · e6 req97，378.94 ms MCP · AXPress 在原生调用前拒绝，0 个事件。

原件涉及 2026-11-08 实机结果。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-060-expert-popup-live/element-click-ab.zh-CN.md`。 内容摘要 `da9bab778e01d449`。

[同月目录](INDEX.md)
