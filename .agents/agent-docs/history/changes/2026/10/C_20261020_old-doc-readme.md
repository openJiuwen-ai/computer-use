---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/examples/training-notification-experience/README.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# 培训通知：可执行的应用经验

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

适用于 macOS 的 LibreOffice、Mail、Notes。经验包负责完整的界面流程，Agent 只传业务参数。导入和 create(computer) 不操作桌面；普通执行不修改经验源码。

先读各应用的简短接口，再调用对应高层函数。正常路径不要自行寻找控件、打开文件对话框或填写每个输入框；这些步骤已在函数内部实现。未知布局或效果无法核实时，函数报告失败阶段，保留现场让 Agent 接管，不自动从头重跑。

原件 `cua-programmatic-toolkit:docs/examples/training-notification-experience/README.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `5f6883e1a9494b23`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/examples/training-notification-experience/README.md)

[同月目录](INDEX.md)
