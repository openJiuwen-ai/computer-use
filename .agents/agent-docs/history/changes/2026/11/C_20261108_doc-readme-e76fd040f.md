---
topics: ["window-observation", "build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/cold-vscode/README.zh-CN.md"]
---

# VS Code 冷启动首窗读取独立复验

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker02 的 macOS 26.5.2 arm64，VS Code 1.143.1。基线 0780473 与候选 fd2352b 共用已签名驱动 SHA-256 dd35f254fb859aa947a993839f422048b358a04f430ed1c235ecee92a299d4da。每次均使用独立配置、扩展目录和带唯一标记的自有工作区。被测操作经真实公开 stdio MCP 执行一次普通 App.read(full=True)，每次分别记录应用运行实例、实际源码与驱动指纹、公共结果和原生日志。启动夹具属于环境准备，无 SDK 输入。结束时只对精确匹配本次独立配置的自有主进程发终止请求。

同一次读取确实经过空目录、无应用内容根和新工作窗 · 1 次，原始 RuntimeError 复现 · 0 次

## 机制与选择

延迟创建首个窗口的自有 AppKit 程序启动时没有窗口和菜单。首次处理应用对象自身的 AXChildren 请求时返回空结果，再在 AppKit 主线程创建一个真实窗口。夹具通过严格签名检查后部署到 Worker02，二进制 SHA-256 为 8cfa9a3d243c28a04c30be29dc5450ffa1fcdee016e2c87494f11f4787df7816。

三次基线均复现原始 RuntimeError。三次候选均经一次普通 App.read(full=True) 返回真实窗口及其 AX 内容。六次各自启动独立主进程及 MCP 会话，均有完整空目录 #8、无应用内容根 #11、同一生命周期内的新增窗口 #14、同一绑定的真实根节点 #17。夹具自身时间线同步记录先无窗口、随后实际收到 AXChildren 请求、最后发布真实窗口。各次没有原生执行或输入，结束后均重置 MCP 并确认自有进程已退出。

原件 `cua-docs:evidence/replay-200-20261108/cold-vscode/README.zh-CN.md`。 内容摘要 `9bf40c5b34d516ac`。

[同月目录](INDEX.md)
