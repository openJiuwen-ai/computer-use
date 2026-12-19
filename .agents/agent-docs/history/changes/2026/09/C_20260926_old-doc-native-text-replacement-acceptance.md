---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/native-text-replacement-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 原生控件全文替换与键盘焦点分离

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

原生夹具包含正常聚焦、拒绝聚焦、将焦点转回另一个文档的控件。SDK 完整链证明：正常键盘编辑仍有效；后两种控件的全文替换正确；原文档及无关输入框未变；随后无法确认目标的文字和回车没有发送。实际控件日志与截图共同确认结果。新增的原生 setter 空实现用例检查“返回成功但没有改值”仅报告派发、不重放。

最终原生回归位于 .artifacts/focus-preparation-1790423611600/，功能通过，396 个桌面样本未发现前台、鼠标、修饰键和剪贴板变化。npm run build、npm run check、343 项 TypeScript 测试及全部原生 Swift 测试通过。首次运行还修正了测试脚本沿用旧版多窗口选择方式的问题；测试输入策略本身没有通过放宽断言来掩盖失败。

## 机制与选择

CUA Driver 的文本路线：直接对明确 AX 元素编辑，和对进程发送键盘事件是两条不同路线。

Peekaboo 的后台输入：根据值、选区和接收者身份执行原生编辑，并区分不支持与效果未知。

## 验证及边界

.artifacts/research-focus-20260926/review.md：固定提交的开源项目源码复核及不能照搬的前台辅助行为。

.artifacts/input-strategies-20260926/：Codex 对照、原生属性、SDK 调用、图片、测试输出、桌面采样。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/native-text-replacement-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `12c7f5576cb1ec8d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/native-text-replacement-acceptance.zh-CN.md)

[同月目录](INDEX.md)
