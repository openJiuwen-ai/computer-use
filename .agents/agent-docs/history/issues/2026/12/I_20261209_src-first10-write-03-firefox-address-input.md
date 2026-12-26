---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/FIRST10-WRITE-03-firefox-address-input.md"]
---

# FIRST10-WRITE-03：新标签空地址栏输入准备失败

原始问题快照 `FIRST10-WRITE-03-firefox-address-input`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

通过新建标签按钮的元素点击打开新标签，重新观察后，项目已取得空地址栏组合框的引用。对该地址栏执行：

首次调用因 native receiver context is not ready 停止；请求文字未发送，准备动作可能已经产生界面影响。重新观察时地址栏仍为空。


## 定位或复核

固定同一前台窗口，分别通过元素点击和键盘快捷键新建标签，记录地址栏、当前接收者和焦点状态。

对空地址栏与已有值的地址栏进行独立对照，尽量保留原元素引用及其他条件。


来源 `cua_issues:historical/source-records/cua-dataset/FIRST10-WRITE-03-firefox-address-input.md`。

[同月目录](INDEX.md)
