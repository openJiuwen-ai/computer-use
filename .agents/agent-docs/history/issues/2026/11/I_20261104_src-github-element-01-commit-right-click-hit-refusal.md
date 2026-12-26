---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/GITHUB-ELEMENT-01-commit-right-click-hit-refusal.md"]
---

# GITHUB-ELEMENT-01：提交元素右键被命中校验拒绝

原始问题快照 `GITHUB-ELEMENT-01-commit-right-click-hit-refusal`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

当前复合提交右键的owner/被动叶及system精确hit机制已修验；旧3.6.7对象是MenuItem，缺原中心、hit与负origin拓扑，不能追认AXStaticText同因。


## 定位或复核

公共 ControlPart 解析先前排除了具有完整 AXPress 主动作的复合 AXStaticText owner，并将被动 label 上的 ShowMenu/ScrollToVisible 支持动作误当独立控件。修复只为 macOS 元素右键开放这一已证主动作的 owner；已合格 owner 的被动 label/layout 复用同一支持动作判断。独立主动作、可写/焦点能力、父链、窗口及原生最终命中边界保持。请求仍是原 owner 的鼠标右键，不转成 AXPress，也不让模型改选内部节点。

候选 419ccc54、驱动 4f74fa97 的 Rightclick03：一次公开 element.click(ClickOption(button="right")) 保留主 History 提交 public27/native t71，后端绑定内部 controlPart t73。首次原生检查未确认命中，明确未进入调用、effectCount0；原 Gate 刷新同一候选后仅派发一次右键序列。实际为窗口1652、PID39852、点(244,231)的4次进程定向事件，rightDown/rightUp各一次；全局输入0，前台PID及系统光标不变。


来源 `cua_issues:historical/source-records/cua-dataset/GITHUB-ELEMENT-01-commit-right-click-hit-refusal.md`。

[同月目录](INDEX.md)
