---
topics: ["foreground", "window-observation", "build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/capture-content-lifecycle-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 后台窗口截图、黑色内容与捕获生命周期验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16，macOS 26.6.1（25G76）／Apple Silicon，生产源码 f45d3cfb；原生驱动 SHA-256 为 b2cd5169156f7287656e91d2469504401fbc5803024bb321e9d08498fa7445ba。本次增加独立验收入口，并更正先前黑图的证据判读，没有修改生产截图逻辑。

此前 READ-007 把 WPS 属性替换验收的 before.png 记录成黑色主体。复核发现，wps-property-1792126721105441000/ 与 wps-property-1792126577137679000/ 中的原文件字节相同，SHA-256 均为 627f197f025950c9ad7f691814040fba3c6b07581d0fc78b20ce9b4e69f7dc49。Pillow 解码得到 1281×1410 RGBA，其中 1,053,671 个像素为白色；正文采样点 alpha=255。独立 Apple ImageIO 解码也得到相同尺寸和不透明白色正文，人工重新查看可见完整表格。

## 验证及边界

27 次内容、尺寸及 alpha 检查全部通过。人工检查首轮三种窗口图片，与夹具的原生颜色、黑色和 Web 颜色对应；没有把覆盖窗口的内容当作被遮挡窗口的截图。

六个原生进程都以 0 退出；每个会话启动的六条捕获流都有对应停止记录。目录中还出现系统共享 UI 的窗口，未按名称过滤；本次选择始终依据三个准确的夹具标题。新会话身份与旧会话不同。

原件涉及 原文件复核、可重复的独立实验。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/capture-content-lifecycle-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `70347ebae37f7b14`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/read/capture-content-lifecycle-20261016.zh-CN.md)

[同月目录](INDEX.md)
