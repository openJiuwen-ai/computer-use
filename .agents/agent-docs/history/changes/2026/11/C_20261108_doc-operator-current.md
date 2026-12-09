---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/replay-owned-app-admission/d13-058-dual-owned/operator-current.zh-CN.md"]
---

# D13-058 · Worker01 双应用准备与交接

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

等当前 Worker01 原任务正式释放，再接受排他移交。保持主机、客体显示常亮，记录实际地址、前台和原有受保护窗口的 PID、CG、出生时间、bundle。单独记录旧 Wireshark 与旧 Code。脚本中的 --after-handoff 是操作者确认，排他租约仍由调度协调。各 MCP 操作、只读 pilot 和正式派发逐个完成，避免嵌套持有同一个本地调度锁。

此任务文件已在 agent/work/fixtures/services/http_server.py 落盘，尚未启动。历史预检曾看到 lo0 up、来宾账号属于 access_bpf 且 256 个设备可读写。当时没有端口 5000 listener。重新验证新鲜事实。仅在已租用客体的本次 control/ 目录中放入两个宿主文件 launch-owned-guest.sh 与 owned_window_metadata.py，不覆盖已有同名文件。启动器会校验元数据文件和冻结脚本的 SHA、应用版本、真实控制台用户、空输出目录和现时端口。 原始文件部署 · 旧被动网络预检 · 启动器 · 元数据探针

原件涉及 租约与原始初态、真只读准入、原始回放与 hold、终末归还。

原件 `cua-docs:evidence/replay-200-20261108/catalog/replay-owned-app-admission/d13-058-dual-owned/operator-current.zh-CN.md`。 内容摘要 `3e9f70e3d046f815`。

[同月目录](INDEX.md)
