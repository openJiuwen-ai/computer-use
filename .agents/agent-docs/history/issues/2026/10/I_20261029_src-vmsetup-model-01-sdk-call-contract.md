---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-MODEL-01-sdk-call-contract.md"]
---

# VMSETUP-MODEL-01：虚拟机准备阶段误用 SDK 方法与文本合同

原始问题快照 `VMSETUP-MODEL-01-sdk-call-contract`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

状态：已纠正；模型调用问题，不是 SDK 执行缺陷。

2026-10-29 环境准备中，协调者误调用不存在的 App.open()，随后用 typeText() 传入多行内容。两次都在请求输入前停止。正确入口是 App.read() 触发启动；单行插入、换行按键与多行粘贴按各自合同表达。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-MODEL-01-sdk-call-contract.md`。

[同月目录](INDEX.md)
