---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/geometric-layout-20261026.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# Geometric 最终展示：2026-10-26 实现与验收

研发或验收记录。日期 2026-10-26 采用来源文件或批次日期。

过早折叠外部标签。 前置几何关联曾把“时长”标签写入控件 Name 并隐藏独立标签，最终表单阶段可能把该控件并入上方“开始”字段。默认路径现只准备视觉标签关联，字段归属由最终阶段处理。原生明确关系、精确同义内容仍按各自证据处理。

真实输入框与字段组共用 kind。 真实输入框被错误要求具备合成字段的 label/children 形状，从而触发局部回退。现在真实可输入对象为 control，合成字段为 field，多控件字段不虚构唯一输入目标。

## 验证及边界

初次八应用结果位于 .artifacts/geometric-layout-20261026/final-eight/。同行顺序修正后的最终结果位于 .artifacts/geometric-layout-20261026/final-eight-v2/，包括完整正文、块图、各 Pass 决策、回退清单、逐引用恢复记录、token 指标及源码稳定性；初次证据保留。

最终审计：8 应用、25 份捕获、3,210/3,210 个引用、96,797 个原值全部核对；源事实及绑定哈希一致，布局回退为 0。原始数据和逐元素恢复凭证与初次审计完全一致。详情遍历共 15,676 页、16,305,798 tokens，属于离线穷举验收，不是每次 read 的默认输出成本。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/geometric-layout-20261026.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `df14f0b8336b5e2a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/archive/acceptance/2026-10/read/geometric-layout-20261026.zh-CN.md)

[同月目录](INDEX.md)
