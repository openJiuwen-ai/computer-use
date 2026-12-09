---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/ordered-capture/README.zh-CN.md"]
---

# 按已校验的节点顺序构建捕获数据

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

WireValues::new 先拒绝重复节点标识。Query 只把已读取的元素放到节点行，只把属性为空的元素放到未读数组。两组都来自同一次唯一标识校验。因此，normalize_query 可以按原顺序追加节点和对应的字段字典，无须逐次搜索已有键。其余对象组装、关系、失败顺序和采集保持原机制。

候选 1ef7a789… 相比固定的 d4e92daa… 只有这一生产改动，以及三处 Rust 测试断言从旧 JSON 变体更新为实际 host 回包变体。193 项 Rust 单元测试通过。SDK 的 6 对 942 节点和菜单复验按 ABBA 执行，每轮 79 条请求、显式采集和公开结果均与冻结输入匹配。

原件 `cua-docs:evidence/sdk-rust-feishu-read-replay-20261110/ordered-capture/README.zh-CN.md`。 内容摘要 `077b9d31f3d6d18f`。

[同月目录](INDEX.md)
