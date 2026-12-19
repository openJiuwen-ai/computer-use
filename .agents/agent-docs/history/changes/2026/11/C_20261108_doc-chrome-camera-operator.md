---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-060/attempt-001/control/chrome-camera-operator.zh-CN.md"]
---

# D01-060 Chrome 本地站点相机权限

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原 holdout 的 camera.html 已逐字节复制，439 字节，SHA-256 c6dc0d5ac93bd52b2f9b67db6e2cd024c996855013fca0f3107a4d106cea0d57。页面只在按测试按钮后才请求媒体。原始操作和本轮任务要求均只在 Chrome 中把站点权限由 Ask 改为 Block，并验证跨设置页保留。准备与验收可以观察相机站点项，无需启动捕获或改变 macOS 的许可。 历史实机记录

取得客体独占后，记录原前台、Chrome 进程和可见窗口。确认 8123 无监听，再用本次静态目录起 python3 -m http.server 8123 --bind [网络地址]。精确 URL 的返回摘要须等于原 SHA。记录服务 PID、命令及文件路径。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-060/attempt-001/control/chrome-camera-operator.zh-CN.md`。 内容摘要 `f7f0edf0275522a9`。

[同月目录](INDEX.md)
