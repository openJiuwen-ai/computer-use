---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE04-MODEL-02-unknown-api-name.md"]
---

# DIVERSE04-MODEL-02 诊断执行者误用 API 名称

原始问题快照 `DIVERSE04-MODEL-02-unknown-api-name`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已纠正当次调用；保留模型问题记录。

opaque 单键诊断中执行者先调用不存在的 computer.get_app，工具返回 AttributeError；本调用没有输入动作。随后按已提供 SDK 使用 computer.app 取得候选并选择正确工作实例。不是 SDK 缺少该接口，不新增别名。原诊断仅一次 pressKey(1)，未因该只读错误增加输入。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE04-MODEL-02-unknown-api-name.md`。

[同月目录](INDEX.md)
