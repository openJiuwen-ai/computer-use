---
topics: ["action-receipts", "performance"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d15-061-fixed-root-live/live-worker01-001/prep-begin-effect-classification.zh-CN.md"]
---

# [macOS] macOS 写入准入超时的效果与清理回执

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

在 QGIS 4.2.3 的自有属性窗口（PID 30192 / CG9742），请求 428 发出固定原生根 5 / scope4 的写入 begin，意图为非全局按键 t。宿主等待 29,999 ms，并在 750 ms 清理宽限结束后以 execution_unknown / effect=possible 结束。原生没有返回该请求的终态或操作令牌，宿主也没有发出对应的 inputContext、execute 或 finish。同一窗口请求 418 得到明确原生终态 deadline_exceeded / effect=none，仍然可以使用该会话。两者应报告相同的输入效果和不同的资源状态。

begin 解析并重验绑定，可能保留 AX 引用、取得写入用桌面租约、注册应用变化观察器、建立原生操作和 SDK 装饰指针活动。显式全局输入路径只检查会话并取得写租约；启动路径检查已有安装记录及身份；可视、窗口、元素路径检查现有作用域。读取准入也走同一原生入口，但没有写租约。租约、观察器和指针活动是资源和 SDK 显示状态。 准入与释放 · 绑定分支 · 观察器注册 · SDK 指针活动

## 验证及边界

候选 3f09733fe4e0570e0767ed99a19d75676f4ce6f9 基于 77d74851538a64936398e2b12c0658b4061f3b2a。仅在协商平台为 macOS 且丢失终态的是写入 begin 时，报告 execution_failed / effect=none / scope_cleanup=unknown。已收到的原生失败沿用原回执，其他平台和 execute 继续沿用各自现有规则。P002 的 inspect inputContext 仍按只读查询分类；写入 begin 使用单独的准入状态。

宿主回归沿用真实 Python 连接定时器和协议解码，以测试子进程接口扣住一次准入回包。固定窗口按键、启动和显式 Computer 按键三组都只发出 begin 和同 ID 的 cancel，保留子进程关闭和退役。第四组检查同一 MCP 批次先前两份回执仍然存在，末尾显示本次 Effect: none 和 Scope cleanup: unknown.，没有第三份成功回执。精确基线四项失败、四个相邻控制通过；候选定向 41 项和 8 个子项通过。变更文件未引入 Ruff 诊断。 阶段回归

原件涉及 能证明的阶段边界、候选与验证。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d15-061-fixed-root-live/live-worker01-001/prep-begin-effect-classification.zh-CN.md`。 内容摘要 `deefbeed536266eb`。

[同月目录](INDEX.md)
