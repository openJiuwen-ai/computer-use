---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-02-request-syntax-and-text-intent.md"]
---

# VMRUN-MODEL-02：执行者请求语法与单行文字合同误用

原始问题快照 `VMRUN-MODEL-02-request-syntax-and-text-intent`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：原事实保存，模型过程摩擦；无SDK行为修复结论。

模型GPT-6.1 Terra。D13-025 client039 Python字面量含未转义换行，整批SyntaxError，任何语句均未执行；040对已观察编辑器typeText多行被明确effect none拒绝，前面的super+End已派发不能撤销。041改paste后保存成功。super+End未实现模型期待的文末插入，最终新说明位于标题前，源任务没规定新增位置所以产物可通过；该按键没有被证明SDK错投。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-02-request-syntax-and-text-intent.md`。

[同月目录](INDEX.md)
