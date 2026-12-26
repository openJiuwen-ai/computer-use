---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/KEY-COMPAT-01-modified-payload-stateful-consumer.md"]
---

# KEY-COMPAT-01：payload-only修饰键候选在Blender未实现预期全选

原始问题快照 `KEY-COMPAT-01-modified-payload-stateful-consumer`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

当前默认ctrlA已逐事件消费并由灰色选区/Left折叠确认全选，仪器错误曾阻断UI；旧payload-only缺modifier状态链有静态风险，但旧默认也曾无高亮，不能单归候选。


## 定位或复核

状态：当前默认原API实采通过；旧 payload-only 候选继续不采用。Root 4afdaa6c6765bb1c719f7cc0cba6ea5a1226788f / driver e9563bfaaa06c67483ed362a9c9b0e7b3f47ca98febc4728ca0cbf4023540c16；不计新增生产修复。旧6ae负例的具体因果未倒推消除，ff618仍未取得本次应用实采；priority: null。

2026-11-03 已补应用消费链：新自有 Blender5.0.0（实际 build a37564c4df7a）factory/offline、独立 BLENDER_USER_RESOURCES，正常导航到 Preferences→Keymap→Name，原文 qaAlpha qaBeta。仪器仅记录公开 WM Event/receiver，不模拟输入、不注册业务 keymap、不修改数据或偏好。观察器延迟到精确 Preferences area/WINDOW region 才附加，modal 只返回 PASS_THROUGH。


来源 `cua_issues:historical/source-records/cua-dataset/KEY-COMPAT-01-modified-payload-stateful-consumer.md`。

[同月目录](INDEX.md)
