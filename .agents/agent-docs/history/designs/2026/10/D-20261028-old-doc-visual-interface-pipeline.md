---
topics: ["window-observation", "architecture"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/visual-interface-pipeline.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# v6 Geometric 最终展示管线与数据合同

设计或调查。日期 2026-10-28 采用Git 提交日期。

新版把几何布局收敛为纯算法：完整显示单位与明确约束 → 共享的行带和对齐锚点 → 递归区域 → 紧凑的行／列与字段计划。它利用位置决定已知内容如何组织，不决定控件能否操作，也不改变内容来源。

对没有声明逻辑顺序的完整局部范围，相同元素与矩形以逐行、逐列或其他枚举顺序输入，应得到相同的成员关系与阅读结构。

## 机制与选择

2026-10-26 的默认紧凑路径已接入父子管线；腾讯会议冻结回放已出现字段内部同行及二级字段。以下为 .artifacts/geometric-layout-20261026/second-meeting/full.txt 历史节选，保持实际编号和字段；新版仍须在本轮固定输入上验收：

完整输出还包含原生动作、Description、内部名称、空日期值、窗口／菜单及选区；这些内容没有由排版猜补。此节说明该源码与冻结样本行为，不代替最终截图及八应用对照。

## 验证及边界

状态：2026-10-27 最终 after-r2 与 invariance-r5 完成，O1–O8 均有相应实现与验收证据。 同输入 25 份快照的 3,210 引用、96,797 原始值、15,676 详情页全通过，0 布局 fallback；19 个独立场景覆盖浮动成员、完整视觉控件及真实 Native 入口。最终读取回归 1,927 项通过、跳过 1 项，MCP 35 项与架构检查通过。八应用文本相对原 before 只减少 15 tokens；这些结果不表示已消除现存采集缺口或跨应用长输出。详细过程、源码身份和限制见本轮记录。验收仍按以下要求解释：

同一冻结事实、绑定及源码版本回放，人工对照截图检查字段、内部行、区域和操作区，不以块数量代替阅读效果。

原件 `cua-programmatic-toolkit:docs/proposals/v6/visual-interface-pipeline.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `7668ca097ca18ce5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/proposals/v6/visual-interface-pipeline.zh-CN.md)

[同月目录](INDEX.md)
