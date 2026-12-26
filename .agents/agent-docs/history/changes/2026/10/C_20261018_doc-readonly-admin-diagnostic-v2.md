---
topics: ["build-runtime"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261018-1942-readonly-query-v2/READONLY-ADMIN-DIAGNOSTIC-V2.md", "cua_issues:windows/issues/CUA-0009/evidence/20261018-2029-elevated-query/admin/READONLY-ADMIN-DIAGNOSTIC-V2.md"]
---

# 只读进程权限诊断 V2

研发或验收记录。日期 2026-10-18 采用来源文件或批次日期。

首个探针已执行一次。UAC 后原 HWND 失效，V1 的窗口身份保护跳过了 GameInput 进程查询，因而没有取得其令牌信息。此限制属于诊断程序，没有产品代码变更。

V2 将历史窗口身份与固定进程查询分开：旧窗口状态继续记录；查询 GameInput 固定 PID 8368 时，在只读进程句柄上核对映像文件名 GameInputSvc.exe，并通过只读进程快照核对父 PID 6548、会话 1。身份不符则不查询令牌。驱动必须匹配当前仓库驱动的完整路径与会话 1。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261018-1942-readonly-query-v2/READONLY-ADMIN-DIAGNOSTIC-V2.md`。 内容摘要 `aed1bc88b93b1f59`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
