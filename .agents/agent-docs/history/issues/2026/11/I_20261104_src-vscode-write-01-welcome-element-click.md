---
topics: ["action-receipts", "input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/VSCODE-WRITE-01-welcome-element-click.md"]
---

# VSCODE-WRITE-01：VS Code 欢迎页元素点击回执派发、界面未前进

原始问题快照 `VSCODE-WRITE-01-welcome-element-click`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

当前三个欢迎按钮physical首效及Explorer rowLayout缺口已修验；原旧欢迎AX效果不明、旧Explorer缺hit事实，最终新row调用内还有一次0input frozen拒绝后同Gate刷新。


## 定位或复核

39fbc70a（基e0f8288）仅在NativeElementHitSystem/Selection/ElementPointer所属原生命中子流程增加 rowLayout 证据：原AXRow的直接AXGroup子组、两对象当前同PID/nativeWindow/AXWindow、同完整正有限frame、动作清单完整且仅ShowMenu/ScrollToVisible、Focus/Value/Text明确不可写。非直接关系、独立主动作、未知能力、其他成员/窗口/服务以及scroll/drag均不借此放宽；仍用原有有界候选和逐事件固定点复核。

签名f78435c7在同一保留的92000/Main8101/README未打开初态，fresh Row88唯一 Element.click() 即选中并打开正确own README preview/editor，文档URL/图中两行内容及磁盘65B SHA一致。实际只向PID92000/window8101点(57,163)发一组process[8,5,1,2]，PREPARE0、全局鼠标/键盘/剪贴板0、FG/cursor不变。没有公开坐标补救或已发送后重放。


来源 `cua_issues:historical/source-records/cua-dataset/VSCODE-WRITE-01-welcome-element-click.md`。

[同月目录](INDEX.md)
