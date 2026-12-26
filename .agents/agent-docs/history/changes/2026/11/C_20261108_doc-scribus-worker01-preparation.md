---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-072/attempt-001/control/scribus-worker01-preparation.zh-CN.md"]
---

# D11-072 Worker01 的实际准备

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

租约前 Scribus 1.6.6 已运行，PID 417、主窗 CG92。现有 CG146 为未提交的 New Document 向导，已选 A4 纵向、单页、毫米且未开启自动文本框。主窗 Save、Close、Print 与画布操作均不可用，窗口图显示没有已打开的文档。原前台是 Safari PID438，另有未显示的 Scribus Script Console CG93 和 Story Editor CG145。直接用现有空向导建立本轮唯一自有文档，未另启进程或设置用户偏好。该路径需要同样证明无已打开文档与向导为空。出现受保护文档或不能确认前台模态归属时，应停在观察。 租约前原生窗口 向导与空主窗

若另一台干净桌面无 Scribus 进程，可在独占准备阶段用 /usr/bin/open -n -a /Applications/Scribus.app，保存前后 PID/CG 和版本。先用已编译的本地窗口清点程序确认实际进程，--require-none 在已有 Scribus 时以非零退出并保留清点输出。进程相异并不足以证明偏好独立。当前实机 1.6.6 没有验证 --prefs 对既有配置的隔离边界，本轮没有使用。 只读清点工具

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-072/attempt-001/control/scribus-worker01-preparation.zh-CN.md`。 内容摘要 `980f2d4a1f7dd765`。

[同月目录](INDEX.md)
