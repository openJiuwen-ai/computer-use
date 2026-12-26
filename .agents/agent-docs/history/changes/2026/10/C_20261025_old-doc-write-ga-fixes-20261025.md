---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/write-ga-fixes-20261025.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# [macOS] macOS 写入差异修复（2026-10-25）

研发或验收记录。日期 2026-10-25 采用来源文件或批次日期。

真实 Preview 原后台 CmdL／CmdZ 回执已派发但没有相应图片效果，Codex 对应 App CmdZ 能恢复图片。原 execution54／55／56 保存在 preview/raw-executions.json。它不是尚未发送输入的选路拒绝，不允许原调用自动取得前台重放。

协调者对已安装 Codex 原生服务 26.1015.1001540、SHA ef4f4dc20e64ee29027bf178f553c0c39b9cfa517a4cd39734510259f23c058a 做 REA 身份核对及 LLDB 离线指令分析，实际运行时分支仍未知。静态差异没有直接移入生产策略：本机离线 CGEvent 构造证明 virtualKey55 的 modifier 事件即自动成为 flagsChanged（type12），项目和 Codex 都不能仅从构造器名字认作普通 keyDown；private／combined source 的 L／Z 字符也均正确。

## 机制与选择

本轮仅处理写入。A 串行使用已安装项目 MCP 与 Codex cua_repl 比较对应原子操作；B 离线定位、修改和隔离构建；协调者审查边界与发布状态。不提交会议、不发送消息，也不把双方失败或不同寻址的恢复操作记作项目独有缺陷。

原始 MCP execution21 / inputContext2160 对原对象 t460 的 identity、withinScope、enabled 均为 yes，无模态阻挡。目标几何 (877,559,330,30) 位于原窗口及列表内，但 app 按点查询只返回原标准窗口 t61，两条指针 offer 因此成为 insufficientEvidence。公共 ControlPart 不能把祖先窗口当作文本的子部件，这个边界本身正确；丢失的是原生“粗祖先命中”与“另一个控件命中”的区别。

## 验证及边界

长文字仍有明确差异：同一 30 秒调用预算下，旧项目输入未能完成 1,200 scalar，Codex 对应完整输入成功；不能把部分前缀或两端其他失败当作本卡通过。先前 v9 只合并单次验证内重复 AXWindows 读取，虽计数证明 200 store／400 hit／200 原 getter，安静实机仍仅 1,108／1,200，因此未采用。v10 的确切 CG 窗口描述 API 也未直接采用：只读热态基准的新旧中位数近似，不能按 API 名字宣称性能改善。

后续原生 200 scalar 实测成功但总计 13.49 秒，原生约 12.273 秒；inclusive boundary 约 9.634 秒，其中 NativeWindows 3.731 秒、applications.windows 5.854 秒。原 AXWindows getter 约 3.183 秒、native parent 查询 2.546 秒、catalog 0.925 秒；额外原窗口 mapping 的 rowIncluding 约 2.140 秒。native window ID、target 初始化及验证均只有约百分之一秒量级。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/write-ga-fixes-20261025.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `b70abc39a60661ed`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/control/write-ga-fixes-20261025.zh-CN.md)

[同月目录](INDEX.md)
