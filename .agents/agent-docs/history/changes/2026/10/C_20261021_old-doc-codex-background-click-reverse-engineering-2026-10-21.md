---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/research/control/codex-background-click-reverse-engineering-2026-10-21.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [macOS] Codex macOS 点击路线补充逆向（2026-10-21）

研发或验收记录。日期 2026-10-21 采用来源文件或批次日期。

sendClick 在 0x100703808 调用构造实现 0x10075c4d8。它使用 NSEvent.mouseEventWithType:location:modifierFlags:timestamp:windowNumber:context:eventNumber:clickCount:pressure:，再取其 CGEvent。

写 flags、全局位置 · 0x10075c690、0x10075c6a0

## 机制与选择

SyntheticAppFocusEnforcer.State 分别保存：

applicationIsActive：应用实际活跃状态。

## 验证及边界

宿主 · /Applications/ChatGPT.app，bundle com.openai.codex

原生组件 · @oai/sky/Codex Computer Use.app/Contents/MacOS/SkyComputerUseService

原件 `cua-programmatic-toolkit:docs/research/control/codex-background-click-reverse-engineering-2026-10-21.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `457fa82a6fdd7be5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/codex-background-click-reverse-engineering-2026-10-21.zh-CN.md)

[同月目录](INDEX.md)
