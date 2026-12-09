---
topics: ["verification"]
relations:
  related: ["I_20261103_cua-0082-diff-root-context-full-fallback", "I_20261103_cua-0083-diff-baseline-eviction", "I_20261103_cua-0084-diff-local-format-failure", "I_20261103_cua-0085-diff-missing-coverage-provenance", "I_20261103_cua-0086-diff-table-packaging-noise"]
sources: ["cua-docs:diff-delivery-root-cause-and-fix-20261103.zh-CN.md"]
---

# 差分遗漏：根因、机制修复与验收记录

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

基线源码为 develop 的 ba5f738cd2f68f1be17c91771042d65d48782ce8，叠加工作区已有的读写与 MCP 改进。本次增量修改 Python 观察交付链，没有调整原生写入选路、权限策略或应用特判。

原始 DeepAgent 运行：~/.computer-use/agent/runs/20261103T112448Z-f3737fbe/events.jsonl。用户已确认因反复尝试而主动中断。

## 机制与选择

日期：2026-11-03。承接 19:25 DeepAgent 记录分析。

用户要求：根本上解决 diff 遗漏。这里的交付目标保持此前共识：模型默认收到已见原生范围的变化；初次观察、原生对象替换或显式请求全文时交付完整内容。不能把正常 AX 演进、展示降级、缓存压力变成要求模型反复读取全文的理由。

## 验证及边界

这次关闭的是已确认的差分丢失路径及相同交付链上的缺口，不代表整个 SDK 已达到 GA，也不宣称原 DeepAgent 业务任务已经修复并成功重跑。聚焦搜索快捷键、目标过期、写后观察采集超时等仍按各自机制另行处理。

用户正常操作、AX 动态重建或实际大规模页面变化，可以产生较大的合法 diff。后续优化应继续区分“真正的新身份／新内容”“采集不完整”和“仅展示策略变化”，不能通过名字对齐引用、吞掉 read notes、将未知视为已删除来降低输出量。

原件 `cua-docs:diff-delivery-root-cause-and-fix-20261103.zh-CN.md`。 内容摘要 `2f3203b211ca171f`。

[相关 · 同一原生范围新增语义根会使 diff 回退全文](../../../issues/2026/11/I_20261103_cua-0082-diff-root-context-full-fallback.md) · [相关 · 新基线因容量失败时旧基线也丢失](../../../issues/2026/11/I_20261103_cua-0083-diff-baseline-eviction.md) · [相关 · 局部展示失败或格式变化触发整份差分退化](../../../issues/2026/11/I_20261103_cua-0084-diff-local-format-failure.md) · [同月目录](INDEX.md)
