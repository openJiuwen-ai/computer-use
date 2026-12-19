---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/control/windows-start-search-2026-10-14.zh-CN.md", "document-revision:bc36c0ce2f7d0f082abcfd631cd628f32e08beb3"]
---

# [Windows] Windows 开始菜单与跨进程搜索修复

研发或验收记录。日期 2026-10-14 采用来源标明的日期。

原轨迹共 12 次工具调用，最终通过搜索框 Return 打开应用，但过程中多次失败：

pressKey("super") 被拒绝 · 共同键名校验与 Windows 编码仅把 super 当修饰键 · 允许单独 Windows 键，发送完整 down/up；strict shared 仍拒绝系统键

## 机制与选择

2026-10-14。基于真实 ReAct 轨迹中的“从开始菜单打开腾讯会议”，在同一 Windows 11 登录桌面复现，使用公开 Python API 验收。桌面模式为明确配置的 exclusive。本文记录具体机制及证据，不代表所有 Windows 应用均已通过。

## 验证及边界

没有腾讯会议名称特判。 Start 的专门支持仅为 Windows 键语义及 Skill 使用说明；跨进程树、归属检查、直接接收者和读取调度都是通用机制。

原生对象与操作仍一致。 COM 类型库在构建时从系统生成 Interop.NativeUIA.dll；树中的引用保留同一原生对象。写入前仍复核 RuntimeId、窗口生命周期和归属，关系引用不直接授予输入权限。

原件 `cua-programmatic-toolkit:docs/research/control/windows-start-search-2026-10-14.zh-CN.md`。 版本 `bc36c0ce2f7d0f082abcfd631cd628f32e08beb3`。 内容摘要 `f94063b86d96be31`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bc36c0ce2f7d0f082abcfd631cd628f32e08beb3/docs/research/control/windows-start-search-2026-10-14.zh-CN.md)

[同月目录](INDEX.md)
