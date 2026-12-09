---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/generic-selection-acceptance.zh-CN.md", "document-revision:ea43d80afb07de6ddaa15418e33428a27835736a"]
---

# 自定义集合选择：能力识别及实际效果验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

2026-09-26，macOS shared。此次补齐自定义集合的选择路线，没有解决 LibreOffice 当前状态下的后台焦点问题，也没有把 OSWorld 任务改记为通过。

此前 selectionTarget 仅接受 row、cell、特定 text field 和 menu item。实际界面的幻灯片缩略图属于 AXUnknown；其父容器声明支持 AXSelectedChildren。仅凭角色排除会漏掉符合系统选择协议的自定义控件。

## 验证及边界

第 1、2、6 页前后构图、可见文字及换行未见明显差异；窗口缩放不同，不构成像素级或精确几何保持证明。第 6 页标题与中央图片的重叠两份都有。

第 5 页保存后已成功重新观察，说明文字可见且靠左。但模型报告的“三行标题”“没有重叠”不可靠：截图中黄色标题实际分成四行，白色说明文字与 STATEMENT OR 所在行交叠。本次没有 Before 第 5 页的直接对照，不能把这一现象归因于任务修改，也不能声称该页无重叠。

原件涉及 原因与实现、原生夹具、LibreOffice 与 ReAct 结果、人工复核截图的限制。

原件 `cua-programmatic-toolkit:docs/generic-selection-acceptance.zh-CN.md`。 版本 `ea43d80afb07de6ddaa15418e33428a27835736a`。 内容摘要 `fa3da641da127c32`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ea43d80afb07de6ddaa15418e33428a27835736a/docs/generic-selection-acceptance.zh-CN.md)

[同月目录](INDEX.md)
