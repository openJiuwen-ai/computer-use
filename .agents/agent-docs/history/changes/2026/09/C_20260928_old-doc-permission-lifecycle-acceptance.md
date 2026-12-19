---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/permission-lifecycle-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 首次权限检查与服务生命周期验收

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

原来的 npm run permissions 只打印原生检查结果，即使三项权限全部为 false 仍退出 0；也没有显式请求权限的命令。这会让安装脚本把“检查完成”当作“已经就绪”。Agent 启动原本会拦截缺失权限，但只有统一的手动设置说明。

现在普通权限检查仍只读；npm 命令只有在 accessibility、screenCapture、input 都严格为 true 时退出 0，缺项、拒绝和检查错误都退出 1。原生 --check-permissions 的 JSON／退出约定不变，避免破坏宿主解析。

## 验证及边界

独立签名、未授权的驱动副本 · 本机与虚拟机均返回三项 false。通过 LaunchServices 启动，避免把已授权终端／SSH 宿主的继承权限误当作首次安装状态

未授权的独立启动器 → Node → 原生驱动 · 真实 npm 权限命令退出 1，列出三项缺失；真实 Agent 启动在权限检查处退出，尚未进入模型调用。绕过启动器直接用 SDK 只读计算器，明确返回树与截图 permission denied，且没有截图；未发送输入

原件涉及 问题与修改、实际结果、尚未证明的部分、后续补齐：新虚拟机正常授权和整机重启。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/permission-lifecycle-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `ed8fbccc8bd71d6b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/permission-lifecycle-acceptance.zh-CN.md)

[同月目录](INDEX.md)
