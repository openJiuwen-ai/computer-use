---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-041/attempt-002/evidence/worker01-download-firefox-closeout.zh-CN.md"]
---

# D01-041 Firefox 下载实机结果

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

第二轮使用 Firefox 159.0.1、SDK 0d3b6d6 和签名驱动 2168d4a5。签名原生读取将本地文章和 Downloads 设置绑定同一个私有 Firefox 窗口 PID 55195、CG 10511。初始首选目录为系统「下载」，下载前询问未勾选，测试目标目录为空。冻结文章通过回环 HTTP 返回 195 字节原件。实机启动时，预置脚本误判了 lsof 必带的描述符记录。复核回环监听、Python 程序、argv、cwd 和完整 HTTP 内容后，只继续启动原计划的 Firefox，同一个服务未重新启动。 初态 · 启动恢复

DeepAgent 完成 Firefox 下载路径设置、原文章「另存页面为」和文件验证。正式客户端 23 次调用含重置，耗时约 106 秒。独立关闭旧设置标签并重开后，签名 UI 显示 [本机路径]，偏好中实际 browser.download.dir 与 folderList=2 也匹配。目标目录只有一个准确命名的 article.txt，归档的 195 字节逐字节等于冻结原件。所有 11 个非 Firefox 进程接收阶段都能逐项绑定已确认的 Firefox 文件面板或其子面板，接收者实查为 Apple AppKit 的 OpenAndSavePanelService。全局输入、外部输入和系统权限选择均无实际派发。

## 验证及边界

DeepAgent 完成 Firefox 下载路径设置、原文章「另存页面为」和文件验证。正式客户端 23 次调用含重置，耗时约 106 秒。独立关闭旧设置标签并重开后，签名 UI 显示 [本机路径]，偏好中实际 browser.download.dir 与 folderList=2 也匹配。目标目录只有一个准确命名的 article.txt，归档的 195 字节逐字节等于冻结原件。所有 11 个非 Firefox 进程接收阶段都能逐项绑定已确认的 Firefox 文件面板或其子面板，接收者实查为 Apple AppKit 的 OpenAndSavePanelService。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-041/attempt-002/evidence/worker01-download-firefox-closeout.zh-CN.md`。 内容摘要 `1d9a19fab10c3d4c`。

[同月目录](INDEX.md)
