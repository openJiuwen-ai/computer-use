---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-04-chart-title-doubleclick.md"]
---

# DIVERSE-WRITE-04：图表标题正确坐标双击后未立即进入编辑

原始问题快照 `DIVERSE-WRITE-04-chart-title-doubleclick`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

两次y383位于标题下方，明确模型误点；正确y350已完整HID但标题即时选择层级未知。当前合法图表初态定向双击首效不能解释旧选择状态。


## 定位或复核

当前不能断言SDK丢失双击，也不能把正确point未进入editor全部归为模型错误。图表包含标题等子对象，普通UI可能先选择图表/标题再进入编辑；本次流程先误点改变选择，缺少“同一明确图表/标题选择状态”下的单次物理双击对照。已知response9图表selected、response10后不再列selected、response12后又selected，仅说明层级选择发生变化，不能填补标题即时状态或应用输入语义。

待root另安排owned副本：记录图表/标题分别是否选中、editor有无和新鲜完整图，从相同初态分别执行一次Codex物理双击与一次项目ClickOption(count=2)正确标题点，随后只读，不先补focus、不连续换点。若原子双击双方都只选择图表，应记合理UI流程/文档说明而非输入失败；若物理双击进入editor而项目未进入，才支持SDK点击时序/派发差异进一步定位。未执行此对照，不深入逆向。与cell点击对照/修复不可互相代替。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-04-chart-title-doubleclick.md`。

[同月目录](INDEX.md)
