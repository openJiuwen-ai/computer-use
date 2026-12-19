---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/snapshot-review-20261028.zh-CN.md", "document-revision:75c4faf727ebe7422f16af486633af6e41ba4369"]
---

# 89 项历史快照差异核查与回归修复

研发或验收记录。日期 2026-10-28 采用来源标明的日期。

完整的 89 项编号、原请求哈希、决定、来源事实、变更前后文本哈希及行为测试见核查清单。

独立格式化输出的原生 ID · 70 · 预期变化。该入口没有同次读取的详情交付保证，必须保留原 ID；普通 compact Snapshot 仍可将 ID 放入详情。逐个核对原 ref、原 ID 和非文本字段。

## 机制与选择

日期：2026-10-28。核查起点为 9afcc2ed2c9917e719981bb0d1e73394d9757b85；对照此前同步记录中的 89 个失败标识，逐项确认来源、字段保全和行为合同。原始失败日志仍保留，不改写为通过。

## 验证及边界

新增 22 项独立行为测试：空选区及布局 9 项、ID 6 项、差异输出／冻结输入 5 项、读取预算／备注 2 项。覆盖原事实不变、引用不重绑、known-empty 与 missing/null 分离、聚焦／选区排除、水平／垂直布局、可逆展开、未知输入拒绝及菜单预算边界。

最终序列化复核还发现，递归排序 JSON 键会破坏原请求与索引哈希的重建关系。更新过程已改为保留原记录及嵌套映射顺序，4861 条请求逐条重建哈希全部一致；另加 1 项快照完整性测试守住此合同。该修正没有改变已核准的期望值。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/snapshot-review-20261028.zh-CN.md`。 版本 `75c4faf727ebe7422f16af486633af6e41ba4369`。 内容摘要 `8012b76fbd624aa3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/75c4faf727ebe7422f16af486633af6e41ba4369/docs/archive/acceptance/2026-10/read/snapshot-review-20261028.zh-CN.md)

[同月目录](INDEX.md)
