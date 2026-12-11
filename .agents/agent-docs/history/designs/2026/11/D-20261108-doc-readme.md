---
topics: ["window-observation", "agent-integration", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/environment/d01-043-plan/README.zh-CN.md"]
---

# D01-043 · Worker02 Firefox 真实读取准备与验收

设计或调查。日期 2026-11-08 采用来源文件或批次日期。

冻结原任务要求读 Firefox Settings > General 的默认浏览器标签，关闭并重新打开设置后读同一标签，结束时关闭设置，整个过程保持操作系统默认浏览器不变。原账户类型为本地测试配置，无 Firefox 账号要求。仅看同一个未关闭的设置页两次不满足第二条。

精确历史配置是 [本机路径]。Worker02 之前的静态核查确认原目录存在，Firefox 安装路径是 /Applications/Firefox.app，版本 159.0，bundle ID 为 org.mozilla.firefox。目录存在不证明当前运行状态或设置。Worker02 静态核查

## 机制与选择

只有在 root 明确交接 Worker02 的独占桌面后执行。本目录脚本尚未连接客体或运行。以下命令作为运行计划。使用调度器确认过的 Worker02 地址和受信 SSH 配置。历史观察地址为 [网络地址]，实际运行前用 lume ls 验证。Worker01 不参与。

将最后一条输出保存为 default-handler-before.json。这里的读回是 Firefox 之外的独立 AppKit 进程，使用 NSWorkspace.urlForApplication(toOpen:) 查询 HTTP 和 HTTPS URL 的默认处理应用，取实际 bundle ID 及路径，不打开 URL、不联网、不写系统偏好。只有 HTTP/HTTPS 结果均明确指向同一个非 Firefox 应用且运行中的 Firefox 列表为空，才启动已获本轮复用授权的独立配置。任何空结果、Firefox 默认、结果分裂或外来 Firefox 都不重设系统或杀进程，保留前置阻塞。

原件 `cua-docs:evidence/replay-200-20261108/environment/d01-043-plan/README.zh-CN.md`。 内容摘要 `e295a6021fc7475c`。

[同月目录](INDEX.md)
