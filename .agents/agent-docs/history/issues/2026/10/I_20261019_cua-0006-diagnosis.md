---
topics: ["foreground", "window-observation"]
relations:
  follows: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/diagnosis.md"]
---

# [macOS] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界 · 定位

CUA-0006 的定位。编目日期 2026-10-19 采用来源登记日期。

本项将“内容已变但画面未生产”与“输入尚未被应用消费”拆开。前者已经在百度网盘和哔哩哔哩通过 Codex 同意图、项目独立读图及无新输入的解除遮挡实验确认；后者仍在 CUA-0005，不被本项修复解释。

原生路径：NativeCapture 为固定 window ID/PID/几何建立新映射；WindowCapture 每次取 SCShareableContent 并调用 SCScreenshotManager.captureImage。WindowSharing 的帧回调不供图，没有旧帧替换。Python 常规顺序为 AX→图像，两个采样各有区间，capture 时间只描述采集，不描述应用提交像素的时间。

匹配版本与实现链、前台原始选段、原实验和剩余不确定性保存在本卡 evidence 中的 a-occlusion-review.md / a-background-event-review.md / a-capture-review.md。Electron官方22文档说明 macOS 遮挡使 page visibility=hidden；Chromium108 WebContentsViewCocoa → OnWindowVisibilityChanged → WasOccluded → WasHidden → SetCompositorVisible(false)，解除遮挡走可见链。

来源 `cua_issues:issues/CUA-0006/diagnosis.md`。

[原记录 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](I_20261018_cua-0006.md) · [同月目录](INDEX.md)
