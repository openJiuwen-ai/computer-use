---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/screenshot-coordinate-audit-20261027.zh-CN.md@e4bb8a1943c3", "document-revision:e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38"]
---

# 截图到点击坐标路线检查

研发或验收记录。日期 2026-10-27 采用来源标明的日期。

本机 App／Window 的原 PNG 坐标路线未发现固定偏移。 主屏、较大窗口、实际位于负坐标副屏的窗口、父窗口加 sheet，各 9 个点，共 36 次单击，目标视图收到的点都落在标记中心，记录误差为 0 AppKit point。没有观察到重复 Retina 倍率、标题栏漏算或 sheet 原点串用。

确认存在显示缩图造成坐标空间错配的条件。 实际 App PNG 为 2301×933，默认图像交付测试被宿主缩为 2048×830；点击接口仍解释原 PNG 像素。右下标记原坐标 (2256,888) 在缩图上约为 (2008,790)，如果直接把后者送入 App.click，就会差 (-248,-98) 个原图像素。

## 验证及边界

使用独立 AppKit 夹具在视图内绘制 3×3 色块。点击点从实际 PNG 像素分析取得，不使用 AX 几何选点；夹具在 mouseDown 中记录真实视图位置、屏幕位置、点击次数与目标窗口。测试截图先交付给模型，再派发操作。

主屏标准窗口 · 760×552 · (40,823)，标题栏含在截图内 · 9 · 0 point

原件涉及 当前调用链、图像交付／显示缩放、原生操作验证、Computer 桌面图与其他平台、版本、回归与无效试次。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/screenshot-coordinate-audit-20261027.zh-CN.md@e4bb8a1943c3`。 版本 `e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38`。 内容摘要 `b867edb7e4043b31`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38/docs/archive/acceptance/2026-10/control/screenshot-coordinate-audit-20261027.zh-CN.md)

[同月目录](INDEX.md)
