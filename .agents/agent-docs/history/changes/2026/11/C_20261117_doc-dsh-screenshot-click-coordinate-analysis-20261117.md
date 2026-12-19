---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:dsh-screenshot-click-coordinate-analysis-20261117.zh-CN.md"]
---

# DSH 截图点击的坐标链与本项目改善方向

研发或验收记录。日期 2026-11-17 采用来源标明的日期。

2026-11-17。DSH 使用 dsh-v0.2.2-rc.3 的 38a6a5c9。本项目源码对照 efficiency-rust 的 90ffb4bf，与 ~/Codes/computer-use 当前分支的 macOS 单窗采集一致。此次在 macOS 26.6.1 做了自建 AppKit 窗口的原生截图对照，并核对现有 MCP 坐标回归。原生截图实验只采集该夹具，未切换前台、发送点击或执行模型请求。 前次整体对照

Swift 采集指定窗口。 使用实际进程和 WindowServer 窗口编号选择 SCWindow。核对 CG 窗口和 ScreenCaptureKit 的几何，要求采集内容填满窗口范围，关闭单窗阴影与子窗口。请求图片的两轴尺寸分别为 ceil(contentRect 的 point 尺寸 × filter.pointPixelScale)。返回 PNG 的尺寸必须与请求一致。捕获结束后核对窗口仍在原坐标，返回实际 PNG 宽高、窗口尺寸与窗口编号。 原生截图 · 采集完成

## 验证及边界

局部改 macOS 单窗采集，优先解决小控件丢细节。 在已选择的同一窗口构造同一个 SC filter，以实际内容范围和 pointPixelScale 取得原生上限，再按现有像素、字节与最大边预算决定捕获输出。记录实际编码尺寸，保留原几何及来源。覆盖附属弹层、同窗口跨 1×／2× 显示器、纯平移和视口变化。在同一组合图里验证各源图保留自己的变换。对已有窗口仍无可靠几何的情形保留观察与其它合法输入路线。

模型只提供确切图上的点，执行路线显式选。 复用现有 Target 和图像反变换，给参考 Agent／MCP 可执行的图像句柄。原图、裁剪及放大图各与它自身的来源和变换绑定。优先用已知任务窗口及其菜单，直接交付清晰图，避免将任务窗口缩成整桌面的小块。保留每次显式读取语义。由模型说出想操作哪张图及位置，SDK 自动换算，按调用方选的 App 或 Computer 路线执行。

原件涉及 DSH 从图片到点击、对「点歪」和「点不到」分别取证、真机对照确认本项目采集丢失了一层细节、推荐改造与验收顺序。

原件 `cua-docs:dsh-screenshot-click-coordinate-analysis-20261117.zh-CN.md`。 内容摘要 `abedbcbbd4178ae7`。

[同月目录](INDEX.md)
