---
topics: ["target-binding"]
sources: ["cua-docs:evidence/coordinate-foundation-20261105/codex/findings.zh-CN.md"]
---

# Codex CUA 坐标鼠标接收者解析：静态证据

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

Codex 的坐标鼠标路线不把应用 PID 当作当然的事件接收者。它保留 App、所选 AX 窗口、可选点中 AX 元素、实际接收 PID、接收窗口 ID 和窗口几何这些不同事实；接收者可为跨进程 UI 服务。 当前二进制能证明该机制，不能证明每个真实场景必走某条分支。

但也不能把 Codex 当作“AX 完全缺失仍无条件执行”的实现范本。 本入口必须先找到 frame 包含坐标的 WindowUIElementProtocol；AX 叶节点可缺失，跨进程候选缺失时的一些情况仍会失败。

## 验证及边界

UIElementProtocol.actualPID (0x1007b29bc) 取 AX 对象后调用 AXUIElementRef.actualPID (0x100704a9c)，其正常原生分支在 0x100704ba8 调 SystemSoftware.AccessibilitySPI.getActualPID (0x100260b90)。因此它有独立于普通 App pid 的获取路径。SPI 实际动态符号名在当前产物被间接加载，本次不把某个猜测的 _AX... 名字写成已证实事实。

日期：2026-11-05。只作安装产物离线 LLDB 反汇编和文件映射读取；没有启动、附加或改变桌面。目标为 SkyComputerUseService arm64，SHA256：e798d6a292fb5d93536ae9f6954e9809f0833bcf38d1ff50624f1e2268723dea。

原件涉及 已还原的判断顺序、system-wide AX 不完整时具体如何处理、actualPID 的语义证据、对本项目的可用启示（提案，不是产物事实）。

原件 `cua-docs:evidence/coordinate-foundation-20261105/codex/findings.zh-CN.md`。 内容摘要 `69f60503ba2aace0`。

[同月目录](INDEX.md)
