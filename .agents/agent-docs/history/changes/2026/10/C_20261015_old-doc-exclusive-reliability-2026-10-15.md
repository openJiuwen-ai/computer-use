---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/control/windows-exclusive-reliability-2026-10-15.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# [Windows] Windows 独占桌面：最小化读取与面试 demo 可靠性

研发或验收记录。日期 2026-10-15 采用来源标明的日期。

日期：2026-10-15；基线 a790773，直接修改 main 工作区。用户授权 Windows 阶段全屏接管、独占电脑。本记录区分执行日志、通用机制验收和真实应用效果，不作为 GA 发布声明。

录屏对应运行：tools/react_demo/runs/2026-10-14T14-09-48-060Z-xhbg1thm/trace.jsonl。共 72 次模型调用、71 次工具调用，显式工具错误在 21、49、63 步；未发生上下文压缩，窗口配置为 1,000,000 tokens。原始轨迹不改写。

## 机制与选择

最小化窗口仍可发现，但内容采集未恢复窗口，截图拒绝最小化状态 · exclusive 的绑定窗口观察在读 lease 建立后、持有桌面互斥锁时异步恢复窗口；UIA 内容采集还可准备该窗口前台。检查实际 IsIconic、可见状态和原 HWND／PID／进程出生时间／generation。目录枚举及 shared 不激活或恢复窗口；根窗口关闭后不改绑。

## 验证及边界

tools/archive/v5/acceptance/windows-element-click.py 经公开 SDK 验证实际 Qt 回调：原生 Toggle 只改变 checked，元素鼠标单击触发 clicked；双击打开条目；下拉项触发 activated；多行粘贴的实际正文正确。外部窗口完全遮挡时拒绝点击，见证编辑器不变。

同一夹具连续三次“最小化 → 读取恢复 → 点击 → 聚焦并粘贴”，检查实际最小化／活动状态、正文、回调计数和截图。shared 读取保留最小化；目标关闭后旧 App 拒绝读取，没有转投同进程的见证窗口。追加 Outlook／模态修复后的最终构建复核也通过：.artifacts/windows-element-click-20261015T040535/report.json。

原件 `cua-programmatic-toolkit:docs/research/control/windows-exclusive-reliability-2026-10-15.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `f997c5efe4ba2be0`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/research/control/windows-exclusive-reliability-2026-10-15.zh-CN.md)

[同月目录](INDEX.md)
