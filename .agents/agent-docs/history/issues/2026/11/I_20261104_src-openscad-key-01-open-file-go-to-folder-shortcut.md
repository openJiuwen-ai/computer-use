---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/OPENSCAD-KEY-01-open-file-go-to-folder-shortcut.md"]
---

# OPENSCAD-KEY-01：Open File路径快捷键的实际效果未确认

原始问题快照 `OPENSCAD-KEY-01-open-file-go-to-folder-shortcut`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

旧GoTo六次postToPid完整，但仅拍父picker不能排除独立sheet；其它旧版本还涉及外部提示。当前原App后台经必要置前后service定向首效可用。


## 定位或复核

新owned OpenSCAD2021.01进程84738的Welcome正常Open按钮打开Open File。将已观察Calculator空白区正常选前台后，原Open File截图明确ownerForeground=false；009唯一 App.pressKey("super+shift+g") 首效出现Go to Folder，010原App树确认modal sheet／路径输入框635，冻结图已实际查看。未输入路径、未Return、未选文件或F5/F6/F7；011正常Escape取消已确认GoTo。旧20252/enclosure及其他应用未修改。

内部第一receiver准备明确notDispatched／preparationUnavailable，原Gate在同调用授权foreground准备（activate＋AXRaise）后，第三execute仅一次请求键序列，6次CGEvent.postToPid至已证native-service PID84791/window3093；globalKeyboard未用，鼠标位置不变。准备与请求键发送分开，不能把它称纯后台消费或手动重试。


来源 `cua_issues:historical/source-records/cua-dataset/OPENSCAD-KEY-01-open-file-go-to-folder-shortcut.md`。

[同月目录](INDEX.md)
