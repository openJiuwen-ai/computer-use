---
topics: ["action-receipts", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/element-path-replay-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d", "cua-programmatic-toolkit:docs/archive/acceptance/element-path-replay-acceptance.zh-CN.md"]
---

# 层级定位与经验重放验收（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

增加 app.find(path, { timeoutMs? })，同步返回一个延迟定位的 Element。路径保留 role/name/identifier 条件，每次动作前重新查询所选窗口的原生无障碍树，随后进入原有元素输入流程。数字 app.element(ref) 仍绑定原来捕获的对象。

第一段在所选窗口内查找；后续段只穿过匿名布局包装，具名容器和子菜单是语义边界。每一段都必须唯一。找不到和明确禁用允许有界等待；有歧义、观察不完整、路径改变立即停止。查找只依赖本次匹配和层级判断所需证据，不因无关可选 AX 属性缺失而阻止操作。

## 验证及边界

TypeScript 单元与集成测试 377 项通过，包括动作前新绑定、不重放已派发动作、跨窗口拒绝、文字分页和数字别名保留。

Swift 原生回归通过，包括同名项、容器重建、匿名包装、循环与不完整分支。

原件涉及 实现范围、实机验收、真实经验包、自动验证与边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/element-path-replay-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `da9f7460ae485438`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/agent/element-path-replay-acceptance.zh-CN.md)

[同月目录](INDEX.md)
