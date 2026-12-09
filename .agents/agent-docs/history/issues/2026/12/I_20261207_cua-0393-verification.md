---
topics: ["input-routing"]
relations:
  verifies: ["I_20261207_2211_cua-0393-d11-011-directed-xml-row"]
sources: ["cua_issues:issues/CUA-0393/verification.md"]
---

# [macOS] Inkscape 定向点击 XML 子行误折叠父行 · 复验

CUA-0393 的复验。编目日期 2026-12-07 采用原件引用的最早有日期批次。

旧窗口定向鼠标路线省略了按下前的窗口内移动。GTK 树已收到目标子行的按放坐标，仍用上一次悬停检查父行的展开箭头。候选在同一窗口接收者上先更新窗口内位置，再发送一对按放。

当前驱动从三个独立进程、原 D11-011 SVG 副本和原 Inkscape 1.4.4 复验。每次只移动隔离测试窗来把父行箭头对齐实际指针，按原定向调用展开后保持物理指针位置不变，原截图坐标一次点中子行。三次均读到该子行的 xlink:href，父行维持展开，回执均记录用户前台未改变。 first · repeat2 · repeat3

GTK 接收者夹具另有旧按放折叠父行、新序列选中子行的直接事件对照。另一轮物理指针在窗外时，定向准备未能展开父行，该轮没有进入原子行点击。本次关闭覆盖已展开且原悬停在父行箭头的错目标故障，窗外准备与实际指针活动仍需独立测量。

来源 `cua_issues:issues/CUA-0393/verification.md`。

[复验对象 · \[macOS\] Inkscape 定向点击 XML 子行误折叠父行](I_20261207_2211_cua-0393-d11-011-directed-xml-row.md) · [同月目录](INDEX.md)
