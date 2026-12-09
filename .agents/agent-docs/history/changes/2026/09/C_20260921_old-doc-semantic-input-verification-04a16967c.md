---
topics: ["input-routing", "foreground", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/semantic-input-verification.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# 无需键盘焦点的 AX 文本写入验证

研发或验收记录。日期 2026-09-21 采用来源标明的日期。

验证参考 CUA 的路线：直接对已观察的编辑器写入 AXSelectedText，而不是先要求该编辑器成为键盘焦点。替换完整内容时，先设置并回读 AXSelectedTextRange；输入和提交保持分离。

从既有验收工作簿复制出独立文件 SemanticInputProbe_20260921.xlsx。后台打开后核对其窗口标题和 AXDocument，所有实验写入均指向该副本。原生诊断程序只允许修改该测试标题下的文本字段，未通过全局鼠标或键盘操作。后续聚焦使用项目现有 SDK。

## 验证及边界

核对与本机版本对应的 LibreOffice [网络地址] vcl/osx/a11ytextwrapper.mm：

setValueAttributeForElement 是 TODO 空实现，不能仅凭属性可写或调用成功判定文字已替换。

原件涉及 目标与方法、实测结果、源码解释与边界、恢复及文件检查、补充：Codex Computer Use 对照实测。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/semantic-input-verification.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `ca6262721ef30c04`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/archive/acceptance/semantic-input-verification.zh-CN.md)

[同月目录](INDEX.md)
