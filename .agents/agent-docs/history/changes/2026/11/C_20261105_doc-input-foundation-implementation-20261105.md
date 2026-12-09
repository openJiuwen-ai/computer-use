---
topics: ["input-routing", "verification"]
sources: ["cua-docs:macos-input-foundation-implementation-20261105.zh-CN.md"]
---

# [macOS] macOS 坐标输入基础实现与真实验收

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

2026-11-05。状态：本轮 macOS 输入基础改造已提交并合回 develop；腾讯会议完整后台表单链通过，同版用户共存真实证据独立复核通过。主仓源码构建、零事件联通、相关集成检查和既有修改保全核对完成。本文保留每阶段失败与验证边界，不宣称全部平台或整体 GA 已完成。依据已接受并更新的提案。

主仓：[本机路径]，开始时 develop=7a05ce1272c3967e786a4d7ba17cb0d29a976536。

## 机制与选择

原始 Computer 不需要 read／capture／AX／窗口目录 · 明确 GlobalTarget／全局输入分支，复用执行生命周期；直接原生事件 · quiet-raw、quiet2-focus-change 的无 read 输入和新进程／焦点变化回调；主仓 fresh Computer 零事件 wire 联通 · 已实现并验证所列真实输入；主仓源码／构建／联通已核对，未把零事件 smoke 写成真实输入重跑

Computer 与对象范围保持独立 · 原生最终全局终端检查本次入口；清理对象自动 HID 与受保护全局分支 · 已通过的 scoped／opaque／panel／coexist 对象链零 globalHID；raw 为实际 globalHID · 已有真实证据；不外推全部路线

## 验证及边界

coexist-final/report.json 使用与最终腾讯会议链相同的驱动 30587e2751a0542aabce827999253391764fe3ec64c6738bb5eb45562adc921b。初始 SDK 坐标点击已经完成并验证释放，随后单次 App.type_text 将 240 个字符全部输入原接收者 PID 74929。观察线程在真实文本出现后切换至 peer PID 74944，确认切换时文本仅为 segme，即 5／240 字符；后续用户又切换至第三个应用 PID 30266、移动鼠标并持续按住鼠标 button 0。

原报告仍为 passed=false，不能写成原脚本直接通过：旧 harness 要求全系统 released()，因用户仍按住全局鼠标而额外等待约 5.022 秒后失败。它还要求 peer 一直前台，只允许用户移动鼠标，没有覆盖用户继续切换第三个应用的正常共存状态。两项条件都超出了 SDK 本序列的输入／归还责任。实际 SDK 调用耗时约 4.728647 秒，不把验收器额外等待归为输入耗时。

原件 `cua-docs:macos-input-foundation-implementation-20261105.zh-CN.md`。 内容摘要 `daf43a8fd28d77a7`。

[同月目录](INDEX.md)
