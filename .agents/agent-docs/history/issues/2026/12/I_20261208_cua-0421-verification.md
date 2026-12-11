---
topics: ["input-routing"]
relations:
  verifies: ["I_20261208_0241_cua-0421-d12-003-audacity-selection-digit-click"]
sources: ["cua_issues:issues/CUA-0421/verification.md"]
---

# [macOS] Audacity 选区秒位元素点击未聚焦 · 复验

CUA-0421 的复验。编目日期 2026-12-08 采用来源标明的日期。

使用 Audacity 3.7.9 arm64 和 D12-003 的原音频副本。修正档案中的目标顺序，原第 7 步实际点击结束时间的秒位。后续再点击开始时间的秒位。

修复前调用原结束秒位 Element.click()，只选到 AXPress，返回 -25200，选区保持 0 秒。点击同一控件截图点后，按相同键读回 4 秒。 原元素点击 · 同窗坐标对照

应用内命中报告持有子区域的原父控件。独立采样确认子项可写焦点和交互声明，子项及父项实际归属原生窗口相同，九个可读区域在目标点不重叠。系统级命中返回覆盖它的另一进程。 点位诊断 · 独立 AX 样本

来源 `cua_issues:issues/CUA-0421/verification.md`。

[复验对象 · \[macOS\] Audacity 选区秒位元素点击未聚焦](I_20261208_0241_cua-0421-d12-003-audacity-selection-digit-click.md) · [同月目录](INDEX.md)
