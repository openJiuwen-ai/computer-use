---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/control/windows-uia-nvda-cua-driver-2026-10-13.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Windows] Windows UIA NVDA 与 cua-driver 读写调研

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

以下按 2026-10-13 工作区核查，不是发布版本能力清单。当前 Windows 后端已经有 MTA、RawView、原生对象保留、Pattern 动作、基础 TextPattern、身份／归属检查和 SendInput 结果处理；不需要将这些基础机制推倒重做。相应入口见 Program、读取、引用保存、原生动作、键盘路线。

界面发现 · Win32、UIA 桌面直接子节点、焦点、命中测试和事件互补 · 明确窗口归属；不把同 PID 所有节点归入当前 App；暂时不可见与真实销毁分开

## 机制与选择

同进程两个文档及模态窗口 · App 不改投其他文档；弹窗归属明确；关闭根窗口后旧引用失效

HWND 读取只返回空壳 · 其他入口能补充相关界面，且不把其他窗口内容并入当前 App

原件 `cua-programmatic-toolkit:docs/research/control/windows-uia-nvda-cua-driver-2026-10-13.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `7697616ce9038ff6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/control/windows-uia-nvda-cua-driver-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
