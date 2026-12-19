---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/full-a11y-presentation-design.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Full A11y 展示设计

设计或调查。日期 2026-10-09 采用Git 提交日期。

本方案只设计 a11y 完整观察（full）的压缩、映射和文本展示。使用现有采集结果，不设计 diff、输入路线、窗口发现算法、截图处理或新的 Agent API。

目标是让模型像人一样识别界面对象：一个 Wi‑Fi 导航项展示为一行，一个带说明的开关展示为一个控件；有意义的分组、独立控件和状态仍能看清。

## 机制与选择

每个展示编号都必须对应真实的原生绑定；布局标题不能凭空获得可执行编号。

原始编号可以有空隙，不为了排版重新编号。

## 验证及边界

本方案只确定默认 full 投影，不新增 raw 参数、详情模式或 Element 方法。

Swift 的完整绑定和采集结果仍用于现有执行、诊断和后续观察。模型调用现有 Element.read() 时仍是该范围的 full 观察，必须保留显式请求的根对象，不能把整个请求根折叠成无入口的空结果。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/full-a11y-presentation-design.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `14fb860c13f15b43`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-09/full-a11y-presentation-design.zh-CN.md)

[同月目录](INDEX.md)
