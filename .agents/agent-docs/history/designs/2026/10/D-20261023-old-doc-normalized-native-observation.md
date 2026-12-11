---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/normalized-native-observation.zh-CN.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# NativeObservation：面向公共展示管线的统一事实图

设计或调查。日期 2026-10-23 采用来源标明的日期。

日期：2026-10-23。状态：统一模型及管线接入已实现，自动回归与 macOS 分项实机验收通过，见接入与验收记录。本文确定 NativeObservation 的职责；驱动传输载体沿用原始图方案，此前实施证据见原始图实施记录。本文不修改 Agent API、输入策略或驱动对象寿命。

NativeObservation 是三端原生采集结果经过平台归一后，交给公共无障碍语义组织、压缩和展示管线的完整起点。 它保存界面事实、原始结构、可操作引用及读取限制；不提前合并、删除、重排界面节点。

## 机制与选择

实现按以下边界推进，各阶段独立回归：

合同与样例。 固定类、公共角色／动作／关系目录、字段状态和三端映射表。用真实采集夹具覆盖已有信息，注明尚未采集字段。

## 验证及边界

三端同等按钮／输入框／开关 · 同一公共字段可处理；原生实现类型不进入算法

节点同时有 Name、Value、Text、RangeValue · 内容分别可访问，不以优先级覆盖

原件 `cua-programmatic-toolkit:docs/proposals/v6/normalized-native-observation.zh-CN.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `6f7e77e8031d5865`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/proposals/v6/normalized-native-observation.zh-CN.md)

[同月目录](INDEX.md)
