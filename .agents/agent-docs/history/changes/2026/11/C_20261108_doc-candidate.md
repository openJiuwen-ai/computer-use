---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/runtime-7835cdf/candidate.zh-CN.md"]
---

# D01-058 裁剪开关的点击候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

macOS 上的 Chrome 156.0.8078.80 将 DNS 开关报告为 AXCheckBox / AXSwitch，控件位置 (988,828,27,1) 与祖先滚动区 (22,139,1200,690) 的下沿重合。原 SDK 的点击准备只为与已知视口没有可见交集的元素提供滚轮路线。此处交集仍有 1 点高，普通原生命中只得到滚动区内的布局祖先 t131，对精确开关的点击发出零次原生调用。相同初态的另一轮，对原开关显式执行一次 AXScrollToVisible 后，仍是原对象、原窗口、原滚动区，控件尺寸恢复到 27×17。开关、提供方和磁盘字段均维持初态。原始 V3 A/B

候选 7835cdf93142787ac739ed48e220da3d39a8721a 从 b0b14edfd3f377904ef00acf330ab0f4a02f080a 建立。仅普通单次左击的定向路线可使用这一步准备。元素需要已经报告一段紧贴实际滚动区垂直边缘、至多 1 点高的可见范围，并声明 AXScrollToVisible。只有普通路线无法确认点击点、应用级命中确认为同滚动区内的被动祖先，且系统级窗口命中仍是原窗口时，才允许准备。原控件如果已经可点击，则直接沿用正常点击路线。

## 验证及边界

原生 NativeWindowScrollExposure、NativeElementPointerContinuity 和 NativeUnifiedPointerPolicy 通过。把几何条件恢复成旧的无可见交集阈值后，新增断言在原 27×1 几何上失败。测试也覆盖内部细条与窗口边缘、显露后仍裁剪、已经完整可见，以及 AX 返回不确定后保持点击未派发并禁止再显露。原生通过记录 · 阈值对照

Python 单元测试 1993 通过、1 跳过。Ruff 0.17.4 报告 2711 条现有问题，候选与 B0 的统计逐字节一致。新增 Swift 文件通过 swift-format lint --strict，提交通过 git diff --check。Python 记录 · Ruff 候选 · Ruff 基线

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/runtime-7835cdf/candidate.zh-CN.md`。 内容摘要 `40588ee6261516ac`。

[同月目录](INDEX.md)
