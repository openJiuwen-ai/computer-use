---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/host-cancellation-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# [macOS] macOS 长文本取消、清理及新会话恢复

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

范围：公开 Python SDK 到真实 macOS 驱动的输入生命周期。宿主为 macOS 26.6.1、Apple Silicon；使用独立 AppKit 测试应用，shared 且关闭前台辅助。没有操作用户文档。源码基线为 7320ad98，修复复测使用该基线加本轮源码改动；各文件哈希保存在 .artifacts/macos-ga-20261016/host-cancel-source.json。修复后的签名驱动 SHA-256 为 0a1082d0bd690c7880da1b5997b9e296e1546c45cdd1c62384fba5146d4740cc。

先前的 Python Future 清理修复消除了未处理异步异常，但真实输入取消仍失败。1e77582e 的长文本试验在应用收到 8 字符后取消；约 1.004 秒后驱动以 -9 退出，期间又收到部分前缀。该次还被验收脚本错误的异常类型断言打断，不能作为完整恢复通过。

## 机制与选择

原生 preparedText → InputPacing.validate 把同步校验耗时计入 10 ms 按键间隔。如果校验本身已经超过间隔，异步函数可直接返回，没有真正挂起；整个字符串循环遂持续占用 MainActor。取消控制帧、EOF 和信号回调也在主队列，因此无法及时设置取消状态。每个字符前的 Task.checkCancellation() 仍执行，但此时取消尚未被送达。

## 验证及边界

取消不是撤回已投递输入。上述实际试验仍消费了 1–2 个额外字符，接口保留可能已有输入的错误语义。同步系统调用或不响应的原生提供方也不能保证即时打断；强制终止仍是有界兜底，不能被记作正常清理通过。此次修复针对已确认的主队列饥饿，不关闭长文本任意负载、其他应用接收者或跨系统支持的未验范围，也不代表 macOS 已达到全部 GA 门槛。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/host-cancellation-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `42671e871654f21f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/host-cancellation-20261016.zh-CN.md)

[同月目录](INDEX.md)
