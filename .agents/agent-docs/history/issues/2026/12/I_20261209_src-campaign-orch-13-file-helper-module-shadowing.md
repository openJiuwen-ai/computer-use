---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-ORCH-13-file-helper-module-shadowing.md"]
---

# CAMPAIGN-ORCH-13：封存helper受任务脚本同名模块影响

原始问题快照 `CAMPAIGN-ORCH-13-file-helper-module-shadowing`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：工具流程缺陷已修复并完成16项因果与相邻回归；后续真实作业采用持久入口。

Window04的run目录有合法actor代码inspect.py（含顶层await）。未隔离的Python从同目录启动seal_vscode_job.py时，argparse初始化经标准库dataclasses导入inspect，却命中actor文件并报SyntaxError，封存尚未完成。此为helper导入路径问题，与SDK editable包遮蔽、旧归档路径引用残留分别处理；没有重放SDK输入。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-ORCH-13-file-helper-module-shadowing.md`。

[同月目录](INDEX.md)
