---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/full-spatial-presentation.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# v6 full 展示：带操作引用的文字界面

设计或调查。日期 2026-10-28 采用Git 提交日期。

更新：2026-10-26。状态：Geometric 展示主路径已接入，本轮八应用冻结验收完成。Geometric 父子管线已负责候选准备、最终块布局与内容去向；腾讯会议冻结样本已出现多控件同行和嵌套子字段。下文保留完整目标格式，并另列当前实现的实际样式；覆盖范围与剩余复杂场景见验收记录。原生驱动与写入流程保持不变。

目标：把已采集的界面组织成模型可以直接理解和操作的文字界面。模型先看到窗口和区域，再看到完整的控件、表单项与记录；每个操作入口继续指向真实元素。 几何主要用于确定这些组织关系，默认不输出逐节点坐标或矩形。

## 机制与选择

主体 · 压缩原生层级，末端共享行／前缀 · 独立的视觉／语义单元，再选区域、表单、记录或表格

几何 · 局部标签、同行、位置与短链 · 参与区域、控件组成、记录归属和局部顺序的统一决策

原件 `cua-programmatic-toolkit:docs/proposals/v6/full-spatial-presentation.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `703c9cc523f26530`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/proposals/v6/full-spatial-presentation.zh-CN.md)

[同月目录](INDEX.md)
