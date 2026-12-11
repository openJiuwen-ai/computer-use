---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/runner/rstudio-private-profile.zh-CN.md"]
---

# RStudio 独立实例启动与归还

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 的 /Applications/RStudio.app 是 Electron 版 2026.10.1+239。现有 GUI 主进程为 PID 419，记录的启动时间为 Sun Nov 8 04:04:14 2026，其 renderer 使用现有 ~/Library/Application Support/RStudio。先将该进程及其项目视为受保护。下述方案已按同版本官方源码核对，仍须由持有独占租约的操作者在现场验证。客体静态进程证据

直接启动应用二进制并将准确 .Rproj 放在 argv。Posit 对已存在的 .Rproj 允许新实例，已有实例的 second-instance 处理器只接收普通文件。Posit 同版本的测试本身用 --user-data-dir=…、RSTUDIO_CONFIG_DIR、RSTUDIO_CONFIG_HOME、RSTUDIO_DATA_HOME 隔离每个进程和 R 会话。Electron 和 RStudio C++ 会话分别解析自己的配置路径。macOS 仍可读取旧版默认值作兼容回退，现场核对新进程未打开受保护项目或写入其 profile。

原件涉及 启动前核对、现场核对门槛。

原件 `cua-docs:evidence/replay-200-20261108/runner/rstudio-private-profile.zh-CN.md`。 内容摘要 `60e9d7edb1fc5501`。

[同月目录](INDEX.md)
