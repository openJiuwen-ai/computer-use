---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/ax-control-resolution-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# AX 控件解析实现与验收

研发或验收记录。日期 2026-09-21 采用来源标明的日期。

已修正后端将交互控件与文本节点混为一体的问题：先聚焦同一控件的交互对象，再解析当前编辑器；不会因文本属性 setter 不可写而否定已经确认的键盘编辑路线。新增真实 AppKit 场景以及原有输入回归通过。

LibreOffice 的原始后台聚焦案例仍未通过。 不能把通用测试成功当作该应用已解决。本轮没有切换 exclusive、抢占前台或移除目标检查。

## 验证及边界

所有下列测试均使用 COMPUTER_USE_DESKTOP=shared。文字结果由独立测试应用记录，包含中文；提交结果由该控件收到的 Return 计数验证，不只检查 API 返回。

AX 控件解析 · 外层聚焦、直接引用文字子节点、共享焦点、聚焦后重建编辑器均能完整输入和提交；矛盾焦点拒绝输入，无关字段未变化 · .artifacts/ax-control-1790002950878/

原件涉及 实际界面验收、LibreOffice 复测、检查命令。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/ax-control-resolution-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `2b17935f6bd3ac05`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/ax-control-resolution-acceptance.zh-CN.md)

[同月目录](INDEX.md)
