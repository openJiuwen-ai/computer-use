---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-REFERENCE-LIFETIME-01-app-observation-wrapper-gc.md"]
---

# WRITE-REFERENCE-LIFETIME-01：重取同一App时丢失已观察元素引用

原始问题快照 `WRITE-REFERENCE-LIFETIME-01-app-observation-wrapper-gc`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

H33/012实际已通过临时 computer.app(25).read(view="both") 发布103 New Database Connection；013重新取同App25后，103报not observed，014重读同103、015调用才成功。不能继续概括为“模型忘read新App”。该模式与本卡公开App包装寿命问题相符，但旧GC时点缺记录；当前修复/K04实机证据独立，不用现成修复倒填旧事件的精确原因。

56–61逐项审阅。


## 定位或复核

003只保存临时computer.app(26).read的Observation，004再取同App26的Name78成功，随后原helper只读查询1次。没有预持App、额外重读或原生lookup绕开；Root核完整18022317B raw及查询原区间、实际代码与facts SHA，全run输入0并已安全释放。仅关闭引用寿命问题，原Combo插入准备仍开放。

Root实机核验。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-REFERENCE-LIFETIME-01-app-observation-wrapper-gc.md`。

[同月目录](INDEX.md)
