---
topics: ["target-binding", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/capture-expiry-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 窗口截图缓存失效与恢复

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-26。来源是 OSWorld 修复复查中发现的截图寿命缺口：后端只保留最近 64 份窗口坐标映射，SDK 则可能在相同 PNG 的连续读取中保留最初已交付的图片和旧 appRef。缓存淘汰后只提示“重新读取”，模型即使再次读到相同画面，也可能继续使用旧引用。详见 原复查。

## 机制与选择

后端将不存在的窗口坐标映射明确归类为 snapshot_expired，报告无坐标输入派发，要求读取当前 App 并交付当前截图。

SDK 收到坐标操作的此类错误后，只撤销该捕获的坐标依据；复用该捕获的窗口句柄一同失效。元素、文本快照及最新键盘观察不因此清除。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/capture-expiry-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `378351462d7ca63e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/capture-expiry-acceptance.zh-CN.md)

[同月目录](INDEX.md)
