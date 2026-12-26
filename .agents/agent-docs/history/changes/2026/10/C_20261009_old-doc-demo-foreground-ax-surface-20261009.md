---
topics: ["foreground", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/demo-foreground-ax-surface-20261009.zh-CN.md", "document-revision:b3a6df443894b0ce1b354e67a1de2946483f8c80"]
---

# 演示置前：无原生窗口的 AX 界面入口

研发或验收记录。日期 2026-10-09 采用来源标明的日期。

最近一次 ReAct 会话 2026-10-09T07-41-55-730Z-vZzbUC 的第 3 步，computer.app("com.apple.finder").read() 返回 demo foreground cannot identify the selected working window。失败发生在演示置前的准备阶段，没有发送任务输入。

原始 AX 读取确认：当时访达没有普通工作窗口，AXWindows 仍包含描述为“桌面”的 AXScrollArea。这个入口覆盖桌面，但 _AXUIElementGetWindow 返回 -25201、窗口编号为 0。它不等价于一个可单独置前和截图的原生窗口。

## 验证及边界

新增 AccessibilitySurfaceProbe.swift：任意测试应用将无原生窗口的滚动区作为 AXWindows 入口。修复前重现同一错误；修复后：

关闭配置，读取成功且前台不变。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/demo-foreground-ax-surface-20261009.zh-CN.md`。 版本 `b3a6df443894b0ce1b354e67a1de2946483f8c80`。 内容摘要 `0df09505378edbfb`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/b3a6df443894b0ce1b354e67a1de2946483f8c80/docs/archive/acceptance/2026-10/control/demo-foreground-ax-surface-20261009.zh-CN.md)

[同月目录](INDEX.md)
