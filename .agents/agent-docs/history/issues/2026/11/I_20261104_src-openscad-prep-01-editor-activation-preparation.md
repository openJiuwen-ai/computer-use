---
topics: ["input-routing", "foreground", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/OPENSCAD-PREP-01-editor-activation-preparation.md"]
---

# OPENSCAD-PREP-01：已观察编辑器点击未能建立激活准备

原始问题快照 `OPENSCAD-PREP-01-editor-activation-preparation`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

原编辑器因激活准备拒绝，Desktop标题恢复；当前普通后台Element通过同Gate置前后定向首效。旧原生实际准备与请求进度未全记。


## 定位或复核

状态：当前普通后台同义原 Element 首效已通过，无新增补丁；旧566激活失败原因仍未知，priority=null。

D15-042 第二续行031的新观察给出编辑器465，032的File菜单读取仅有Apple与OpenSCAD。033调用 editor.click() 报 could not establish application activation before window preparation，结果为可能已改变界面；其后的File菜单读取没有执行。原准备副作用与请求鼠标事件是否发送尚未确定。


来源 `cua_issues:historical/source-records/cua-dataset/OPENSCAD-PREP-01-editor-activation-preparation.md`。

[同月目录](INDEX.md)
