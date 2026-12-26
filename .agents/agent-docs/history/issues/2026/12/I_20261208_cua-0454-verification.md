---
topics: ["project-evolution"]
relations:
  verifies: ["I_20261208_0846_cua-0454-d11-004-gimp-jpeg-real-pointer-differential"]
sources: ["cua_issues:issues/CUA-0454/verification.md"]
---

# [macOS] GIMP JPEG 确认按钮收到正确按放但物理指针在窗外时无效 · 复验

CUA-0454 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，同一按钮实际依赖物理指针状态。原 GTK JPEG 确认窗、同一像素、目标窗口实际收到按放时，物理指针在窗外未完成导出。确认原窗仍在且无产物后，显式全局一次点击生成 RGB JPEG。另一个同类确认窗在实际指针对准时一次定向成功。可接受范围限于此文件确认窗和已读回的一次恢复。

主要证据 · 对照信息

来源 `cua_issues:issues/CUA-0454/verification.md`。

[复验对象 · \[macOS\] GIMP JPEG 确认按钮收到正确按放但物理指针在窗外时无效](I_20261208_0846_cua-0454-d11-004-gimp-jpeg-real-pointer-differential.md) · [同月目录](INDEX.md)
