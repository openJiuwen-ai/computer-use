---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-QGIS-SETUP-01-app-await-and-initial-snapshot.md"]
---

# MODEL-QGIS-SETUP-01：QGIS 被动取证准备中的同步 API 与初始化快照误用

原始问题快照 `MODEL-QGIS-SETUP-01-app-await-and-initial-snapshot`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：本轮准备误用已纠正；属于模型/QA 代码，无 SDK 补丁，不计为 QGIS-POINTER-03 核心点击失败。

2026-11-04，development 派生的新 owned QGIS 47600 / MCP83019d793e59。004 将同步 computer.app(41) 写成 await computer.app(41)，抛出 'App' object can't be awaited；原生 command0、输入0。005 使用同步构造后第一次 App.read(both) 正常。公开实现 src/client/computer.py:69 是普通 def，不能把操作方法需要 await 外推到所有构造器。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-QGIS-SETUP-01-app-await-and-initial-snapshot.md`。

[同月目录](INDEX.md)
