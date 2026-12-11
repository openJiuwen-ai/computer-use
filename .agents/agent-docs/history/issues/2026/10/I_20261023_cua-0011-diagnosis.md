---
topics: ["input-routing"]
relations:
  follows: ["I_20261019_cua-0011"]
sources: ["cua_issues:issues/CUA-0011/diagnosis.md"]
---

# [macOS] 淘宝欢迎层关闭的窗口坐标点击已派发但当次未生效 · 定位

CUA-0011 的定位。编目日期 2026-10-23 采用来源登记日期。

A原图04为1641×1029，capture484978F1…/scope46；05始终绑定它，identity/withinScope/geometry=yes，无blocker。主窗CG目录frame(44,33,1641,1029)，常规image→window变换将(1092,310)映为全局(1136,343)。没有证据把截图点误当屏幕点或重复除2。

已离线查看04、06及Codex07原PNG：X位于约40逻辑像素直径圆按钮中心；Codex点折回1x是(1092.5,310)，仅x差0.5px，静态安全区不支持明显舍入错误。未取得派发瞬间hit/rect，不能作绝对排除。

exec281：begin1636；prepare1638仅background pointer window preparation、confirmed/notDispatched；execute1640唯一pointer_sequence、foreground=false、dispatched/unconfirmed。没有AXPress、foreground prepare或第二次点击。64行完整导出包含后续read，该时间窗backend_diagnostic=0。

来源 `cua_issues:issues/CUA-0011/diagnosis.md`。

[原记录 · \[macOS\] 淘宝欢迎层关闭的窗口坐标点击已派发但当次未生效](I_20261019_cua-0011.md) · [同月目录](INDEX.md)
