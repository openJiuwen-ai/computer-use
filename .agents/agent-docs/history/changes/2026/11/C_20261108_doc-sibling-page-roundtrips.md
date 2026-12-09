---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d16-003-source-query-live/sibling-page-roundtrips.zh-CN.md"]
---

# D16-003 Source 查找的原生往返

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

真实 macOS 对照在同一私有 RStudio PID 89708、CG 7118 上测量带角色的 Source 查找。深链候选 23b773892d53c5fcdddc13af0c6403d8af1d8903 用一次工具调用返回精确按钮，公共耗时 2.155 秒。该轮无输入。此前在相同初态的 2773198 遇到深度 41 提前结束，其耗时不可当成完整成功查找的性能基准。 实机对照

请求 11 的起始主窗 AX 批次已包含按钮 2jay9px885v8u:t519，其原生角色为 AXButton，名称来自 AXDescription。原始查询完成后，独立请求 116 重新读取了这个元素。后续遍历仍须排除同一窗口内的第二个匹配项。现有查询完成的图包含 643 个节点，按钮最短观察路径深度为 32，其他分支最深的最短已证路径为 48。

## 机制与选择

NativeFactCollector.collect 在显式根关系页内仍读取同一源的 AXChildren 与请求跟随的内容关系。decode_query_facts 拒绝重复源属性、缺失的已请求关系、错误槽位以及宣称完整但仍有偏移、cursor 或剩余的关系。当前 NativeGraph._remember_nodes 只登记新节点的关系，避免后来补充查询覆盖已经使用的事实。表格对象是已知根，因此同一页获得的其他完整关系被丢弃。

候选只在 macOS TargetQuery 的零 cursor、确认完整 Children 页上复用其同源的完整内容关系。前置记录必须是确认的零偏移未开始关系，具有相同已知非零总数。新记录必须覆盖所有目标，目标节点在同次查询已有或由当前页实际提供。保留原始计数和完成关系的采样引用，仍通过正常 _relation 和 _contents 遍历发现对象。旧前缀、续页 cursor、不可用槽位、历史成员、未知或冲突事实进入原有显式采集流程。相同规则不扩展到匹配后的写入及其接收者确认。候选没有引入协议字段。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d16-003-source-query-live/sibling-page-roundtrips.zh-CN.md`。 内容摘要 `60c3268ff4f91e21`。

[同月目录](INDEX.md)
