---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-041/attempt-005/evidence/fiji-independent-actor-chronology.zh-CN.md"]
---

# D16-041 attempt-005 独立过程核对

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

冻结要求单帧阈值分割、颗粒分析面积下限 10、Results 每颗粒 Area/Feret，以及 Summary Count 和 Area Mean/Min/Max。实际应用是私有 Fiji 2.14.0／ImageJ 1.54f、Java 11.0.33 arm64，PID 65256，原图 CG 10952。原始 512×512、8-bit 单帧，初态没有 Results/Summary。SDK 0d3b6d6、签名 driver 2168d4a5…。 冻结定义 · 准确初态

e4–19 · 先走 Plugins → New → Macro。实际出现宏编辑器及 Exception，e8 截图显示 Java NullPointerException，堆栈位于 MacroAutoCompletionProvider。e5 写后目录称没有新窗，下一次读已列两窗。e11 尝试向 Exception 发 Escape，SDK 报告键盘归属 Macro，没有请求键派发。e16–18 的编辑器菜单点击因 AX 激活未证实或无坐标路线而拒绝。e19 从仍活动的编辑器菜单找不到 Image。

## 验证及边界

原生 req328 的 Apply 和 req741 的第一次 Analyze OK 都是对本轮 Java 进程的 AXPress。req596 对 Analyze Particles 的 CG 11001 定向发送面积替换，截图再证实实际值为 10–Infinity。掩膜独立截屏的原尺寸区域实际含 256,183 黑像素、5,961 白像素，八连通面积与可见 Results 九行一致。 实际掩膜像素核对

e5 的写后 req97、103、109 到 01:00:09.902 都只列出旧窗口。e6 req112 在 01:00:12.950 首次列出 Exception 和 Macro。归档给出了两个采样边界，尚不能判断两个窗口在何时创建。e50 req943 发生 NSRunningApplication.activate、AXRaise、AXMain，未派发请求的鼠标点击。随后 e51 能读取正确的原图 Plugins 菜单。

原件涉及 原生与终态独立证据。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-041/attempt-005/evidence/fiji-independent-actor-chronology.zh-CN.md`。 内容摘要 `d79a47a91525b105`。

[同月目录](INDEX.md)
