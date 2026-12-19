---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-075/attempt-001/evidence/blender-live-write-cost/captured-click-scope-rechecks.zh-CN.md"]
---

# D11-075 截图坐标点击的窗口复核

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮在 SDK 6a3bebe9d6198983e616dbf42e24595c82065f36 和签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516 运行。取实际 e4 相机和 e7 Mesh 的原生请求 36、114。原生归档 SHA-256 为 ef0189bdb6683298d6f1577325813ab131d44f8172fd9ef446628d307da2f4e7，日志行 309–327 与 1904–1922。

原生 execute · 4184.264 ms · 4256.843 ms

## 验证及边界

仅普通截图坐标点击的非借用前台路线启用。保留坐标转换前的完整范围查询、当前截图文档与严格窗口几何、进程与 AX 窗口身份检查、接收就绪采样后的完整范围，以及每个实际事件前的完整范围。内部就绪采样入口只重复检查写权限、调用期限和取消。同步转换只读原始映射的文档和窗口几何。若新模态、接收变化或外部取消恰好在此发生，就绪之后的完整边界或后续实际投递边界仍在首次输入前拦截。保留 Qt 选项专用范围、限定范围、前台准备交接、Element、滚动、拖动与配对释放的现有入口。作用域变化可能改变读查询之间的错误顺序，验收应以零误投递、正确回执和完整保留既有进度为基准。

在一轮专用诊断中启用 COMPUTER_USE_DIAGNOSE_NATIVE_WORK=1 和 COMPUTER_USE_DIAGNOSE_POINTER_TIMING=1，保留 systemUptime、captureScope.nativeWindows、captureScope.accessibilityWindows、captureGeometrySample 和 input_activity。对齐转换前后、就绪采样后和每次投递，独立证明正好少一次完整范围查询，同时保留三次逐事件检查。原归档只有合计，不能推断这一条的具体耗时。 目录细分 · 原生跨度

原件涉及 复核归属、最小候选与验收。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-075/attempt-001/evidence/blender-live-write-cost/captured-click-scope-rechecks.zh-CN.md`。 内容摘要 `fa276b2baf61d723`。

[同月目录](INDEX.md)
