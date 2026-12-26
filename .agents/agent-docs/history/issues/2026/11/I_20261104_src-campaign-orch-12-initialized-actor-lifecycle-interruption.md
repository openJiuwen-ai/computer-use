---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-ORCH-12-initialized-actor-lifecycle-interruption.md"]
---

# CAMPAIGN-ORCH-12：初始化后操作者及桥接会话不再存在

原始问题快照 `CAMPAIGN-ORCH-12-initialized-actor-lifecycle-interruption`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

Code05遭遇Agent Bad Request后恢复同PTY30152，未重发原请求；调用等待耗尽原core截止，guard在focus/text前拒绝，核心0。Host桥使用相对 client/vm_mcp_session.py，仅按绝对命令字符串筛进程会产生假阴性；以PID和实际cwd核对，不能据此重启live桥。Code06在core首效、inlineclose、resetACK及PTY81058 exit0之后，操作者终态消息又出现Bad Request，不改变已封存成功或清理事实。服务错误根因未解决；实际回执、文件、进程和唯一时钟用于区分，不归为SDK故障。

证据：runs/2026-10-31-macos-vm-vscode-necessary-preparation-05/evidence/core006-cutoff-and-lifecycle-anchor.json、runs/2026-10-31-macos-vm-vscode-necessary-preparation-06/evidence/request-response-orchestration-timeline.json。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-ORCH-12-initialized-actor-lifecycle-interruption.md`。

[同月目录](INDEX.md)
