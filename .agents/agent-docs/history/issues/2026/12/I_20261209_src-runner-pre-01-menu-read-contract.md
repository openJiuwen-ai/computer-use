---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-01-menu-read-contract.md"]
---

# RUNNER-PRE-01：菜单取证时传入空路径

原始问题快照 `RUNNER-PRE-01-menu-read-contract`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：待验证正确调用（模型API用法问题；目标点击尚未执行）。

该命令只读，完整原生日志execute0、input_activity0、原目标click0；随后close/reset/PTYexit0并封存。不能据此认定菜单缺失、点击失败或SDK写入问题。旧8个fake覆盖core/init，不覆盖本次模型选择的空路径，亦不能宣称材料原API漏view必错。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-01-menu-read-contract.md`。

[同月目录](INDEX.md)
