---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/desktop-input-evidence-2026-10-30.zh-CN.md", "document-revision:70ad6fb2f61163849f59274abd89c78b82789660"]
---

# 桌面输入按路线保留证据

研发或验收记录。日期 2026-10-30 采用来源文件或批次日期。

VMRUN-VISUAL-01 的原三个桌面采集都返回 unstable_capture，输入为零。日志只有采集结束的目录，不能重建当时的前置 CG 列表，也不能断定是通知或光标导致变化。2026-10-30 的独立 worker02 只读采集在 RStudio 场景中稳定，未触发拒绝分支诊断；不据此关闭原问题。

源码已确认一个独立合同问题：DesktopCapture.observed() 把整屏任一窗口变化当作所有操作的失效，并清空该观察的键盘资格。窗口几何与该点指针接收者、当前键盘接收者和观察句柄寿命属于不同证据。以下候选只改变它们的组合方式；实际应用首效尚待独立夹具验收。

## 验证及边界

生产入口回归位于 NativeDesktopEvidenceTests.swift，覆盖无关区域变化、透明首矩形下层变化、真实 hit 与目录顺序分离、自身移动后的穿透表面、已观察接收者变更、未知／公开 hit 降级、窗口式桌面背景、明确无窗口、缺失目录、目标／进程／显示变化、独立键盘及失败清理。桌面背景用生产 CG 采样适配器和 NativeDesktopUnit.pointer() 入口，原排除选项会丢掉实际命中 ID；新列表能锚定该窗口，owner／frame／进程寿命／真实 hit 变化仍拒绝。原始整屏拒绝的 red 日志与候选 green 分开保留。

真实夹具验收另行审核准确包，在 worker02 新场景中以正常 AppKit 的无关窗口变化和固定目标／接收者建立机制对照。原版首次拒绝与候选一次公开 Computer 操作的实际回调分别取证，不把夹具结论冒充原 Slicer、Inkscape 或 OpenPanel 的完整复现。

原件涉及 捕获与指针、公开交付和诊断、验证范围。

原件 `cua-programmatic-toolkit:docs/research/control/desktop-input-evidence-2026-10-30.zh-CN.md`。 版本 `70ad6fb2f61163849f59274abd89c78b82789660`。 内容摘要 `f31096f39a1b96fe`。

[同月目录](INDEX.md)
