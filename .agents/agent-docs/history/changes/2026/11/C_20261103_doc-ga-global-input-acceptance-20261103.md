---
topics: ["verification"]
sources: ["cua-docs:ga-global-input-acceptance-20261103.zh-CN.md"]
---

# [macOS] macOS SDK GA：获授权的第三档真实验收

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

证据：result.json、coarse-pointer/state.json 和 diagnostics.jsonl；命令日志 .artifacts/ga-installed-final-20261103-v3/coarse-global-authorized.log。

原背景元素 text 45 minutes 在一次 click 中完成原窗口激活／AXRaise／AXMain，随后走 macos.hid.v1。实际全局事件为 move／down／up，fixture 原窗口接收 [5,1,2]，optionClicks=1、guardClicks=0。唯一 execute 的回执 dispatched、cleanup complete，相关观察 available。激活是显式记录的准备影响。

## 验证及边界

独立只读复核对原始诊断、回执、fixture 状态逐项交叉检查：正例不是仅靠 API success，负例不是仅靠错误名称。两条链覆盖本轮剩余的桌面全局键鼠／scroll／held drag，以及背景元素回退和授权不取消目标约束。已有 captured 定向拖动保留其版本证据，不机械重复同一 held 分支；WindowServer 标准标题栏行为未被冒称已验收。

本轮未改生产，所以先前 v3 普通安装、Web／TextEdit／默认读取以及全量 Python 1035 项、68 subtests 的来源和适用范围不变，不因只改手工断言重复所有测试。运行来源、harness hash 和进程退出证据保存在 .artifacts/ga-global-acceptance-20261103/。

原件涉及 授权、范围与版本、公开 Computer 全局输入完整链、背景元素回退与相邻错误命中、完成判断和边界。

原件 `cua-docs:ga-global-input-acceptance-20261103.zh-CN.md`。 内容摘要 `8c6aa5b0f96479cb`。

[同月目录](INDEX.md)
