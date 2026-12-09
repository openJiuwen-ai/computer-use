---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMWRITE-IMAGE-01-window-pointer-refresh-reads-content.md"]
---

# VMWRITE-IMAGE-01：Window 图像坐标输入前成员刷新仍请求完整内容目录

原始问题快照 `VMWRITE-IMAGE-01-window-pointer-refresh-reads-content`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决。8d 最终包原 Window 图像坐标点击首次打开选择器，三 HID 事件完整、零准备／换路、清理完成；视觉成员刷新保持 visual profile。

公开 Window.click(at=...) 经 InterfacePointerPipeline.run 第73行调用 refresh(controller,ui)。instances/scope.py:157 的 accessibility 默认 True，179行原样交 _discover，后者 app.py:307/308 转 SurfaceReadProfile.ACCESSIBILITY。


来源 `cua_issues:historical/source-records/cua-dataset/VMWRITE-IMAGE-01-window-pointer-refresh-reads-content.md`。

[同月目录](INDEX.md)
