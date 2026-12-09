---
topics: ["agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/semantic-controls-mvp-cross-app-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 控件展示 MVP：跨应用与 Agent 验收

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-23。本报告对应 MVP 总体目标与阶段记录。范围是 macOS、full 展示及其操作入口；模型使用当前配置的 deepseek-flash，桌面操作为 shared。Codex 对照使用 Computer Use skill 1.0.1001068 的 get_app_state({app, disableDiff:true})。

## 验证及边界

局部采集器曾传入不存在的 {full:true} 参数，已改为 Element.read()；局部读取本来就返回完整子树。Automator 实际局部读取已通过。

第一轮模型把“Secondary Actions 没有 Press”误解成按钮没有原生点击能力。Skill 补充主操作已由 clickable 表达，不必重复列 Press。按钮测试夹具同时增加可见计数和提交结果，避免要求模型从没有界面反馈的动作推断结果。这是验收可观察性的改进，不能将随后调用减少全部算成生产后端加速。

原件涉及 1. 证据与审查方式、2. 八应用对照、3. 现场发现和通用修复、展开状态与占位文字、行名称与独立子动作、空单元格共享能力。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/semantic-controls-mvp-cross-app-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `3f6445b50fcd1a06`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/semantic-controls-mvp-cross-app-acceptance.zh-CN.md)

[同月目录](INDEX.md)
