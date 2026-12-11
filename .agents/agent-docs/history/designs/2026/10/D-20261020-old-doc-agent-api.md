---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/agent-api.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 Agent Python 接口设计

设计或调查。日期 2026-10-20 采用Git 提交日期。

read · 观察该对象和请求的子树，保留原范围 · 观察整个请求区域，不自动缩成唯一后代

readText · 读取此引用绑定的准确文字值；已确认的控件值来源可以是内部编辑器 · 只读容器自身绑定的文字值，不拼接所有后代，也不挑某个输入框

## 验证及边界

所有写操作只返回简短回执，不自动生成整树或截图，不更新展示编号或 diff 基线。必要的局部目标／效果确认属于本次动作，不等于自动向模型交付新观察。

dispatched · 请求动作已发送，应用是否处理及业务结果尚未确认

原件涉及 1. 操作对象与人的工作范围、2. Python API、3. App 实例、窗口集合与当前输入范围、3.1 实例身份与窗口归属、3.2 App 与 Window 的观察范围、3.3 多窗口读取与弹窗关系。

原件 `cua-programmatic-toolkit:docs/proposals/v6/agent-api.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `384f9981368be596`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/v6/agent-api.zh-CN.md)

[同月目录](INDEX.md)
