---
topics: ["window-observation", "verification", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/RSTUDIO-OBSERVE-02-startup-read-budget.md"]
---

# RSTUDIO-OBSERVE-02：组合读取未消费展示预算成本（已验证解决并合入7c336f0f）

原始问题快照 `RSTUDIO-OBSERVE-02-startup-read-budget`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：已验证解决并合入Root 7c336f0f，范围为App组合读取先准备未消费的独立window展示、随后重复准备最终context展示造成的可避免预算消耗。最小故障／公共输出与绑定等价、正式d37组合2238项读／查询回归（2 skip）和434项边界检查通过；新owned原App首次read已验收成功，正式pool清理门已通过／Root已精确FF集成。原环境／原生耗时及003失败事实保留，不以后次成功关闭首次异常。

2026-11-04 VMRUN-STATE-01 修复验收的新owned development cohort，实际d37ec970/f3ebaf09、RStudio2026.10.1+239/PID45168/birth09:58:15，正常LS打开 [本机路径]。此前guest无RStudio族，唯一本轮进程/exe/项目已确证。client b0d73a392cf0/003 的 app.read(view='both') 返回 TimeoutError: Interface read call budget exhausted，未交付图树；没有该调用中的GUI输入，Source核心尚未表达。


## 定位或复核

2026-11-04 VMRUN-STATE-01 修复验收的新owned development cohort，实际d37ec970/f3ebaf09、RStudio2026.10.1+239/PID45168/birth09:58:15，正常LS打开 [本机路径]。此前guest无RStudio族，唯一本轮进程/exe/项目已确证。


来源 `cua_issues:historical/source-records/cua-dataset/RSTUDIO-OBSERVE-02-startup-read-budget.md`。

[同月目录](INDEX.md)
