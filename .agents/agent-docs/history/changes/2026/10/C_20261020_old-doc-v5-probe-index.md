---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/v5-probe-index.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 验收辅助工具

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

> 历史探针索引，不能作为 v6 的执行入口。现行入口见验收工具。

macOS AX 超时回归：uv run python tools/archive/v5/acceptance/v5-ax-timeouts.py。独立 AppKit 夹具覆盖慢属性读取、450 毫秒动作／文字替换、短时探测对象复用、2.6 秒动作的未知效果与禁止重放、5 秒采集预算的部分结果及后续恢复；记录原生回调、公开 SDK 轨迹和桌面采样。测试期间保持唤醒，结束后清理自有进程。

## 机制与选择

脚本按故障机制划分，不参与模型解题：

v5-permission-host.py：macOS 全新、未获授权的 LaunchServices 宿主，调用实际 computer-use-permissions，核对宿主及驱动的三项权限均缺失、退出码和授权归属指引。可传 --permissions-command 验证仓库外 wheel；不请求授权、不重置 TCC、不派发输入。若环境已授予该宿主权限，不能记作拒绝路径通过；也不替代用户首次授权后继续使用的验收。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/v5-probe-index.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `653f1cd0f3fd4c88`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/v5-probe-index.zh-CN.md)

[同月目录](INDEX.md)
