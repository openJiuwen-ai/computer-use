---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/READ-BINDING-COHERENCE-01-fresh-facts-stale-action-binding.md"]
---

# READ-BINDING-COHERENCE-01：新观察事实与操作绑定约束不一致

原始问题快照 `READ-BINDING-COHERENCE-01-fresh-facts-stale-action-binding`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：生产机制已修复并验证，已合入 cc6d2492；项目采集／绑定合同问题，优先级3。

未改生产的native collector在一次采集中先注册AXCell身份，后batch读得AXStaticText并发布原ref；registry仍约束为Cell，真实inspection guard拒绝这个刚返回的ref。既有第二次完整collect能够经原reconcile建立新lifetime，旧ref和公开native alias失效，图仍闭合。首次可操作性缺口已由真实生产链最小模型还原，生产修复和验收结果见下。


## 定位或复核

cc6d2492 已合入当前会话分支。同次字段出现正身份冲突时，在原预算内有限确认新身份，由原 registry 建立新 lifetime；最终引用确定后才生成字段、边、文本和游标。正常采集不新增查询，未知不伪造成已确认身份，旧 Element／展示编号不改投。非 Web 新对象不继承旧 self-document anchor，实际父链的文档限制保留。

故障模型先在真实 collector／registry 链复现失败；最终16个原生 coherence 模型、文档身份及53项架构检查、公开 SDK 引用回归通过。Root 独立核对328源码、12修改文件与签名驱动，合入后质量／架构检查通过，已封装运行包并完成无桌面输入 MCP 探针。独立审核无剩余阻挡。


来源 `cua_issues:historical/source-records/cua-dataset/READ-BINDING-COHERENCE-01-fresh-facts-stale-action-binding.md`。

[同月目录](INDEX.md)
