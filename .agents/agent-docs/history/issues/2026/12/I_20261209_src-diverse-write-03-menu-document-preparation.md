---
topics: ["foreground", "window-observation", "documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-03-menu-document-preparation.md"]
---

# DIVERSE-WRITE-03：前台原根菜单命令被文档准备拒绝

原始问题快照 `DIVERSE-WRITE-03-menu-document-preparation`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

response12/execution11双击(320,350)与标题可见位置相符，L45601 HID posted/dispatched，之后未立即得到editor。response14/execution13又双击错误y383；response15先单击正确y350，response16再双击正确y350后完整图已显示标题文本选中，public467 editor可替换，随后标题输入成功。单次正确双击为何未立即进入编辑仍待归因：应用的图表/标题选择阶段、焦点及连续点击语义均可能相关；posted不证明效果，后续成功也不是同初态原子对照。


## 定位或复核

状态：修复中，源码与离线回归已实现，待实机；尚未冻结runtime。证据确认：SampleNativeClickOffers 对application-menu动作明确调用 menuUnit.readiness(enabled:)，该方法先检查 receiverReady()；receiver未知时offer只能是preparationRequired。

改动仅 Control/NativeMenuUnit.swift 的background准备局部组合：在prepare时重新查询receiverReady，当前true则不执行document(for:)及AXMain/AXFocused重选；当前false仍完整执行原document准备。输入context旧ready不缓存。foreground参数/选路不变。无原根替换、同名匹配、预算扩大、新RPC。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-03-menu-document-preparation.md`。

[同月目录](INDEX.md)
