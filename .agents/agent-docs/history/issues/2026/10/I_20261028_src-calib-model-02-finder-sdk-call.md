---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-MODEL-02-finder-sdk-call.md"]
---

# CALIB-MODEL-02 Finder 执行中的模型调用错误

原始问题快照 `CALIB-MODEL-02-finder-sdk-call`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已确认模型误用，调用已纠正并保留误用样本。归属：模型工具使用。关联任务：D02-001。

模型调用不存在的 computer.nativeDriver()、computer.useApp()，未先 await app.element() 就调用其方法，并使用文档不支持的小写 return。原工具分别报告属性错误、协程属性错误或不支持的按键，相关错误调用均未派发请求的输入。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-MODEL-02-finder-sdk-call.md`。

[同月目录](INDEX.md)
