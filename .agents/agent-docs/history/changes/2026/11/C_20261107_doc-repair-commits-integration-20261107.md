---
topics: ["project-evolution"]
sources: ["cua-docs:repair-commits-integration-20261107.zh-CN.md"]
---

# 历史修复移植审查

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

2026-11-07。源系列为 [本机路径] 中的 9afcc2ed..49c85ecd，共 229 个提交，按 43 个机制组审查。目标基线是原仓 develop 的 7a898f4，与审查时的 origin/develop 一致。移植提交 006eced6148402976a3ef2a1c63a31021692ff19 已快进合入原仓本地 develop。按源问题、最终修复和当前路径逐项判断，组合补丁按当前 SDK 的接口与权限边界落地。提交清单 原逐项评审及源 SHA

当前公开 API 以 App 和 Element 为对象入口，窗口由 window= 选择。SDK 按当前输入路线处理准备、派发和影响记录，显式 Computer 全局输入保留独立语义。原系列中针对 exclusive/shared、隐式全局升级或旧窗口包装的修复据此归类。对于同一动作，只在 SDK 能证明同一目标、同一原生机制仍成立时补做尚未发出的部分。

## 验证及边界

Python 单测 1903 项通过，1 项跳过，另有 126 个子测试通过。macOS 原生 52 组中 51 组通过。唯一失败的 NativeInputWindowScope 拖动查询次数断言在未修改的 7a898f4 上也以同一条件失败。新增的原生弹层归属用例已单独运行通过。Python 日志 Swift 日志 基线复现

自建 AppKit 双窗口实测通过。一次 App 坐标点击让后台目标接收输入，后续 App 输入完成预期文本，前台窗口和真实鼠标位置保持原样。5 个鼠标事件、28 个键盘事件都使用进程定向派发。AppKit 回执

原件 `cua-docs:repair-commits-integration-20261107.zh-CN.md`。 内容摘要 `b6c3212770e2253c`。

[同月目录](INDEX.md)
