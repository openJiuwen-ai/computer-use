---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_0051_cua-0410-d12-034-d12-036-console-write-no-effect"]
sources: ["cua_issues:issues/CUA-0410/issue.md#L42", "cua_issues:issues/CUA-0410/issue.md#L83", "cua_issues:issues/CUA-0410/issue.md#L87"]
---

# [macOS] Blender 两条控制台操作回报已派发，复跑未生成产物 · 调查与处置补记

原卡 `CUA-0410` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为控制台输入和执行。 优先级待证。

两条复跑均显示真正的 Console 已打开，最后可读截图仍停在空提示符，输出文件不存在。已将范围从渲染流程收窄到粘贴入控制台、Return 到达或控制台执行前的阶段。

原点击和键盘回执只证实派发。此轮读取诊断 OCR 能看到初始提示符，但没有逐包记录控制台输入栏或命令历史。本轮恢复同版 Blender，邻接驱动在 Video Editing 的 Console 已打开后仍复现粘贴、Return 和直接字符不改变 console.history，最小标记未写出。

原件 `cua_issues:issues/CUA-0410/issue.md#L42`。

## 修复点击准备顺序后的键盘效果

按原卡更新日编目，段落未给出独立日期。

原合成工程的两次后台复跑，在应用内核实原控制台收到定向点击后，原窗口的 V 和 Return 均命中该控制台，实际写出独立标记。每步只派发一次。该记录验证了已建立原编辑器鼠标上下文时的原窗口输入；本轮未用同样的控制条件验收 Video Editing 时间线模板，也未确认外部鼠标移动或局部活动准备不足时仍有键盘保证。 控制台事件与回执 · 独立第二轮 · 点击准备问题

原件 `cua_issues:issues/CUA-0410/issue.md#L83`。

## 两个原布局的实际控制台执行

按原卡更新日编目，段落未给出独立日期。

同一点击准备修复适用于原合成和时间线编辑器。针对时间线原模板，旧邻接驱动在相同后台构型发出鼠标准备和 Shift+F4 后未建立 Console。当前驱动两个独立初态中，各一次定向点击、Shift+F4、粘贴和 Return 令真实控制台写出标记。四次动作前后的系统前台 PID 都是独立见证应用。原合成模板已有两次同链产物，AppKit 和 CocoaView 另直接核验了按下和松开。保持原任务通过情况独立于修复验证。 共享根因与按放证据 实机证据

原件 `cua_issues:issues/CUA-0410/issue.md#L87`。

[原记录 · \[macOS\] Blender 两条控制台操作回报已派发，复跑未生成产物](I_20261208_0051_cua-0410-d12-034-d12-036-console-write-no-effect.md) · [同月目录](INDEX.md)
