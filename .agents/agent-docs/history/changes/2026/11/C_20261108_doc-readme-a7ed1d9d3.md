---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/d15-044-input-context-effect-fix/live-fixture/README.zh-CN.md"]
---

# D15-044 派发前查询回包的实机对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

两组均用生产 MCP、同一签名 macOS 驱动和同一签名 AppKit 夹具。MCP 先用公开 API 观察自有窗口，再执行一次 App.click(at=p, window=window)。驱动实际完成写入 admission 和 inspect inputContext。协议代理校验成功回包的原生类型、同一绑定和定向点击候选，只扣留这一份回包，保留原始内容并转发 SDK 发往同一请求 ID 的取消。若 SDK 发送任何 execute，代理在送往驱动前拒绝并令实验失败。原 AppKit 对照 · D15-044 真实故障

组 · SDK 提交 · connection.py SHA-256 · MCP 预期

## 机制与选择

只在调度器已释放的登录桌面运行。确认没有悬置权限面板、另一自动化或其他 AppKit 夹具，准备该客体已授权的辅助功能和屏幕捕获。运行期间保持前台、指针和剪贴板静止。将 input-context-live-fixture.tar.gz 校验后解包到新的实验目录。

baseline 与 candidate 运行包应放在两个独立的 runtime 目录，并逐个执行 shasum -a 256 -c SHA256SUMS。若未建立 .audit-python，按 baseline 说明建立四个包名链接。以下命令在已解包夹具目录运行，使用客体已有的 Python/MCP 环境。输出使用新目录。

原件 `cua-docs:evidence/replay-200-20261108/d15-044-input-context-effect-fix/live-fixture/README.zh-CN.md`。 内容摘要 `83fe29d61daba7f4`。

[同月目录](INDEX.md)
