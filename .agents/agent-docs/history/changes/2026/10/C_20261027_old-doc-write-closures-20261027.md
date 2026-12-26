---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-write-closures-20261027.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 写入问题的限定关闭与最新复核（2026-10-27）

研发或验收记录。日期 2026-10-27 采用来源文件或批次日期。

本记录仅涵盖 Windows 写入。当前固定候选为 main 工作树（HEAD 505c4a16 加未提交修改），真实 editable SDK、默认 Computer()、无 driver override；912 份 SDK Python/C# 源、183 份 Windows 生产 C# 源。正式 driver SHA256 为 8d6ed43e40c0018d9875c3e1873d786c98dae1b2bb1c660d25c46bb7908530f6，Interop 为 5d2f6daddce406f8ea65bd73a2990c1178fba54090c7e860b821fca79810dbd3，capture 为 2b6110ad60a6772bcc9216…

## 机制与选择

CUA-0022 · Windows 确认原生 Unicode 单行 Edit 后使用当前选区编辑；真实 App 输入固定首次 ready 的接收者，保留身份、焦点、选区及错误进度 · a507 Element 的原 560 标量/640 UTF16 三次完整（1.201/1.665/1.317 秒）；f83f App 三个新 SDK 均完整（1.155/1.149/1.343 秒）；选区/空串/Unicode 插入/Undo、正式 a79a 默认集成通过。这些是各固定候选的既有结果，不是本轮8d6ed又跑三次

CUA-0027 · Windows 物理单击就绪阶段允许已实时命中的原点用这一次请求点击完成正常激活，避免把 SetForegroundWindow 成功当所有单击的先决条件 · 原 ControlCenter 前台三次重建，原 Element 单击均 SendInput 3/3（0.857/0.926/0.763 秒）；正式默认 Element/App 集成通过。后继主语义点击仅使用已就绪的主 Invoke 或 Collapsed Combo/MenuItem Expand，另有 Button/Combo/Tencent 实际效果

## 验证及边界

CUA-0025保留diagnosing/P1候选、完整输入影响likely。晚期查询回调后显式within终检的产品修复和机制回归已合入；完整公开输入故障没有实机证据，不能称已证实P0错写、已关闭fixed或当前GA硬阻塞。真实custom-provider探针曾被自动审批拒绝，未重试或改写绕过。进一步资源只投入安全可验的具体公开故障，不用正常within重复通过替代原故障。

本轮闭合审计（本机原件，不伪称原始图/日志已上传）：

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-write-closures-20261027.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `e27e81d596d8b466`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/control/windows-write-closures-20261027.zh-CN.md)

[同月目录](INDEX.md)
