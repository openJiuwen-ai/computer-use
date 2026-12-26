---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/SCRIBUS-POINTER-01-properties-foreground-unconfirmed.md"]
---

# SCRIBUS-POINTER-01：Properties浮窗点击在前台窗口准备失败，内容未派发

原始问题快照 `SCRIBUS-POINTER-01-properties-foreground-unconfirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

旧Properties请求mouse零派发、前台目的地等待耗尽；当前独立文件普通后台同点首效，但经历模态初态的新例在begin已被历史modal拒绝，是不同阶段。


## 定位或复核

Roota635/66a，两个新独立 --prefs QA实例，旧42376/文档/Prefs保护。先正常GUI新建空Letter文档+Image1/Properties，原同256×216、130,147确为X-Pos文本区（本轮默认in，旧为mm）。独立Finder后台会让此浮窗隐藏。13d3c4ea3193-011唯一原App.click在begin570即被历史modal无法重验拒绝，effectnone、无op/execute/准备/键鼠；这不是旧051的前台准备耗尽，不把它改判为本卡已修。

随后仅正常SaveAs该owned空文档生成新QA-properties.sla（14828B/sha70ed45141d58f7e7c6475479b7a7582dc9e50708a1735f08099a86adb930abea，1个空图像框），退出本轮实例。以另一新empty prefs-file+显式SLA合法独立启动，未经历被观察NewDocument/Save模态。


来源 `cua_issues:historical/source-records/cua-dataset/SCRIBUS-POINTER-01-properties-foreground-unconfirmed.md`。

[同月目录](INDEX.md)
