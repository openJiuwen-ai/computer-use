---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/semantic-controls-mvp-acceptance.zh-CN.md", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# 控件展示与操作一致性：实施与验收记录

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

目标与门槛见 MVP 设计。本记录区分实现完成、效果通过和已知限制；历史阶段的测试数量不代表最终总数。八应用的逐项人工对照、指标和所有模型调用的审查结论见跨应用报告。

## 验证及边界

新增 tools/acceptance/capture-full.mjs，按逐行 JSON 请求采集 full，保存全文、窗口截图、可用总览、原始观察与调用诊断，并记录版本、提交、采样时间和文本指标。它不自动生成“人工审查通过”的结论。Codex 的同状态结果另行采集，再逐控件核对。操作与证据格式见 验收工具说明。

新增 tools/react_demo/tests/acceptance-semantic-controls.mjs，通过现有 ReAct Agent 执行选择列表项、点击一次按钮、替换／追加／回车提交三轮任务。用一次性 AppKit 应用的独立事件日志检查最终值、回调次数和无关字段，并保存模型全轨迹、每轮观察与桌面采样；模型给出的成功结语不是判断依据。当前配置的模型是 deepseek-flash，入口复用模型配置、明确使用本机 shared 测试桌面，不改变用户原配置。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/semantic-controls-mvp-acceptance.zh-CN.md`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `47f3752df7e80b06`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/archive/acceptance/2026-09/integration/semantic-controls-mvp-acceptance.zh-CN.md)

[同月目录](INDEX.md)
