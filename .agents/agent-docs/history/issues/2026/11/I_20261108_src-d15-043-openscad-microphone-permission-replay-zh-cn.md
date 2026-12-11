---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D15-043-openscad-microphone-permission-replay.zh-CN.md"]
---

# D15-043 OpenSCAD 渲染与麦克风权限事件

原始问题快照 `D15-043-openscad-microphone-permission-replay.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker02 使用 e1dae3b68563f4fe409ead1fa571b1123e3ae889 和 OpenSCAD 2021.01。任务进程 PID 12276 由操作员启动，命令行指向自有 main.scad，同一客体另有既有 OpenSCAD PID 384。系统实际提示的主体是 org.openscad.OpenSCAD PID 12276。最贴合时序的触发路径是 F6 启动 CGAL 渲染，随后自有 OpenSCAD 在渲染完成附近检查麦克风，Core Audio 代该进程发起真实权限请求。

以下统一使用 2026-11-07 UTC。客体 TCC 归档为 11 月 8 日 UTC+8。亚秒先后比较使用客体原生日志和客体 TCC 时间，模型宿主时间用于链接工具记录。原生成员为 2026-11-07T22-46-47-855Z-52f3741f-a402-462e-8263-589dac4b7ca4.jsonl。原生归档 · 模型日志


## 定位或复核

隔离权限基线。 只在专用 VM 或可丢弃客体账户复验，启动前记录用户会话、应用构建、精确 PID/启动时间、已知权限前态、当前系统弹窗和前台。每个因果对照从等价快照起步。为 SDK 保留已准备好的 Accessibility、截图及正常输入能力。权限决定仍由用户或独立操作员按该轮授权处理，重置属于独立环境管理步骤。完整复验记录无需实际打开麦克风。

在复验宿主设暂停点。 当正面的系统证据确认当前会话有权限决策面板，例如带服务、应用、请求 ID 的 AUTHREQ_PROMPTING 或独立确认的系统弹窗，锁存该任务为 permission_prompt_observed。记录可用截图、主体、时间、当时进行中的调用，再允许只读和派发后必要的配对释放。阻止本任务新派发并报告，包含 Allow 和 Don't Allow。前台名字、一般应用模态和单纯 preflight=yes 只作观察线索。TCC 日志可能延迟或随系统版本变化，使用前验证该工作器能捕获对应事件；事件源不可用时保留未知，需独立观察确认。


来源 `cua_issues:historical/source-records/replay-200-20261108/D15-043-openscad-microphone-permission-replay.zh-CN.md`。

[同月目录](INDEX.md)
