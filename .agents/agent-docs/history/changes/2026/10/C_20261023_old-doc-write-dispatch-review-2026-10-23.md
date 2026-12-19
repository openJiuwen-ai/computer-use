---
topics: ["action-receipts", "input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/write-dispatch-review-2026-10-23.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# 点击、文字输入与写入派发：跨项目源码对照

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

日期：2026-10-23。本轮比较固定源码、官方系统合同及具体调用顺序，没有执行第三方驱动或向业务应用注入输入，也没有修改产品代码。以下把已实现机制、明确能力限制、待复现风险、建议新增机制分开；源码存在某种风险，不等于本机已经发生该故障，更不构成 GA 验收。

本文保留调研基线。后续Windows最小原生复现、点击与延迟paste修复、普通文字尝试撤回及已知限制见实施验收记录。

## 机制与选择

当前项目：准备前采样 → 准备 → 重采点 → final guard → 一次 SendInput(move,down,up) → 记录真实接受前缀 → 必要时补 release。

CUA foreground同样以一次SendInput发送move／down／up；额外先SetCursorPos、显式多击间隔80ms，结束后等120ms并检查前台／owner后继。本项目显式多击间隔60ms，第二组前再次Guard。两者都没有保证某个down/up按住时长，不能将“同批down/up”直接列为本项目缺陷。CUA实际派发

## 验证及边界

激活与异步旧responder恢复 · 两窗口，激活回调延迟／改焦点；non-key panel／已知modal · Outlook正文／主题、腾讯会议日期／标题始终进入原接收者

最小化／offscreen · 读元素后最小化，再写；读图后几何改变 · 原目标恢复且重采样；旧截图明确过期

原件 `cua-programmatic-toolkit:docs/research/control/write-dispatch-review-2026-10-23.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `f84e4cecba9df097`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/research/control/write-dispatch-review-2026-10-23.zh-CN.md)

[同月目录](INDEX.md)
