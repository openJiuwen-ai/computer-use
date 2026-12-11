---
topics: ["foreground", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/background-first-policy-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 后台优先与前台兜底验收（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

构建、类型／文档／架构检查通过；核心测试 377 项、ReAct 测试 104 项通过；原生 Swift 测试通过；Skill 校验通过。原生编译仍有既有的 unused-result 与 deprecated-init 警告。

扩展 desktop-element-input --keyboard-only --background-first 在 App 级逐字输入并被应用切换响应者时失败：Field B 收到 # 后，Field A 收到 a，随后工具报错停止。此时没有前台输入或前台重试，属于仍开放的 CONTROL-001，不能把本次策略验收当作该竞态已修复。原断言保留，证据在 .artifacts/element-input-1790587397958/。

## 验证及边界

键盘、元素输入、鼠标和应用菜单都先使用后台准备。ForegroundAssist 区分准备与请求派发：原生焦点请求、经过目标校验的编辑器聚焦点击属于准备；请求的文字、按键、坐标／元素点击和原生业务动作属于派发。后台准备明确不可用，且请求尚未派发时，才允许一次前台准备并重新校验同一目标。

目标失效、模态阻挡、权限不足、取消等错误不授权前台重试。请求已经发送但效果不明时不自动换路线重放。无窗口应用的 enabled 原生命令保持后台派发；后台准备后仍禁用的菜单可在已授权的前台重新校验，仍禁用则不发送命令。只读观察不主动激活。

原件涉及 实现边界、自动检查与保留问题。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/background-first-policy-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `e9833b6265d85739`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/background-first-policy-acceptance.zh-CN.md)

[同月目录](INDEX.md)
