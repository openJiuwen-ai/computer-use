---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/search-control-resolution-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 不完整搜索控件子树的输入验收（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

此修复只解决“文本控件已能确认自身接收者，却被附属子树阻塞”的问题，不把缺少接收者证据的任意区域变成可编辑控件，也不保证所有应用的 AX 报告正确。完整 AX 缺失仍依赖已有视觉输入路线及桌面模式。

本轮还发现了独立的应用启动注册竞态：AppKit 注册暂时不可见时，进程身份校验报告 stale_target；后续观察及新一轮原生回归成功。该原始失败保留，未因重试成功宣布修复。诊断测试本身的三秒期限也从“包含进程启动／枚举”改为“请求完成后等待诊断”，359 项主测试通过。

## 机制与选择

跨应用 ReAct 验收中，Xcode 的 Find/Replace 是普通搜索文本框。系统返回它自己的 Value、选区和焦点，但读取搜索／清除按钮等附属子节点失败。旧 inputEditor 将“控制子树不完整”统一处理为无法识别 editor；即使 prepareInput 已建立正确的真实焦点，发送文字前仍被拒绝。模型只好改用 App 输入。

这个问题不属于 Xcode 特例。一个文本控件可以自己接收输入，同时带有非编辑用途的子节点；完整枚举这些子节点不是输入到自身的必要条件。容器内寻找编辑器和确认文本框自身是接收者，需要不同证据。

## 验证及边界

扩展 SearchInputProbe.swift：普通 AppKit NSSearchField 保持真实焦点、选择和编辑回调，只在可选模式里为装饰按钮报告不一致的 AXParent，使控制子树无法完整解析。原生输入事件没有被夹具代理或重定向。

旧后端 1fe4df9 能读取该搜索框，但 Element.typeText 在发文字前拒绝；Search Value 为空、编辑回调为零、旁边的输入框仍为 unchanged。基线保存于 .artifacts/search-edit-1790524393099/。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/search-control-resolution-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `073d4dc0a7baaf33`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/search-control-resolution-acceptance.zh-CN.md)

[同月目录](INDEX.md)
