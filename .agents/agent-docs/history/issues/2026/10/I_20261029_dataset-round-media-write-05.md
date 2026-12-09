---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261029_src-media-write-05-reaper-region-menu-membership"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-115"]
---

# [macOS] 批次复盘 · MEDIA-WRITE-05：Edit Region菜单元素点击被成员归属检查拒绝，另用桌面坐标恢复

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 本场景原元素单次点击已验证通过；修复已集成并完成组合回归。具体 nil-membership 分支未直接记录，不扩大因果结论。

状态依据 · 公开调用await (await r15.element(138)).click()在原请求id10被拒：native target's current window membership is unavailable；明确no action dispatched。随后独立id12调用computer.click(at=(460,149))，listApps观测到REAPER — Edit Region；独立审阅认定该恢复打开对话框。

余项 · 窗口成员归属不可用的原因未诊断，没有同初态独立对照或修复复验；不能因最终文件通过反推原元素点击有效。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-115`。

[相关 · MEDIA-WRITE-05：Edit Region菜单元素点击被成员归属检查拒绝，另用桌面坐标恢复](I_20261029_src-media-write-05-reaper-region-menu-membership.md) · [同月目录](INDEX.md)
