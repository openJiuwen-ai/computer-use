---
topics: ["window-observation", "verification"]
sources: ["cua-docs:d35-app-window-implementation-20261105.zh-CN.md"]
---

# D35：App 统一窗口入口实施与真实操作验收

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

后续更新： 本记录保留 D35 验收时的范围和版本。随后已增量实现 macOS app.close_window(ref)，见CU-006 实施及实机验证；本文“关闭入口未实现”的表述仅指 D35 当时状态。

2026-11-05。对应已接受方案和主实施方案中的 D35。当前工作树已完成公开入口迁移与遗留清理；macOS 的腾讯会议草稿链、TextEdit 双文档和原生 AppKit 多窗口链已实际执行。Windows／Linux 的共享 API 同步迁移，原生行为验收后续完成。本记录不代表整体 GA 完成。

## 验证及边界

本轮真实输入发生在当前工作树构建与导入路径中，未另外重启或验证 Codex 已安装 MCP 宿主，也未重新跑一整轮 DeepAgent 模型任务。所测模型边界是实际 MCP Runtime 的执行和交付。

D35 已实现并在上述 macOS 范围验收。 仍待后续处理：CU-006 关闭窗口的正向生命周期证据、CU-007 菜单关闭后的观察噪声与前台租约，腾讯会议时长 AX 路线／离屏菜单准备及观察预算等既有机制缺口，Windows／Linux 实机链。不要把这些缺口藏在“旧 Window 类已删除”的结构性完成声明中，也不应为了宣称 GA 完成而放宽公共检查或改变已确认范围。

原件 `cua-docs:d35-app-window-implementation-20261105.zh-CN.md`。 内容摘要 `c1a5f4cb01857d8f`。

[同月目录](INDEX.md)
