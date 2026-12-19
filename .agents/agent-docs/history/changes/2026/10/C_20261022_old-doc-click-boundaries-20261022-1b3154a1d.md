---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-click-boundaries-20261022.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [Windows] Windows 元素点击命中与语义修正

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

日期：2026-10-22。基于 main e6a1dcec94ffd29222940621f0a7842d1d725e8a 的已有未提交工作树。此轮修改 Windows 元素指针证据、公共 Windows 动作映射及点击拒绝诊断，不修改公开 API 或协议。前一轮合同见点击 Pipeline 验收。

原生元素点位／最终守卫 · UIA 命中结果只记入布尔值，未参与就绪；正确 HWND 内的另一个控件也可能收到点击 · 命中原目标或后代可确认；实际父链交汇且位于另一独立控件分支时构成冲突；保留其他未知证据

## 机制与选择

点位选择 · provider 点或矩形中心被覆盖时，直接拒绝会丢失元素其他可点击位置 · 仅在确认冲突时查询最多 9 个附加点，限于原元素／窗口／显示器交集，共用请求期限和 150ms 可选查询预算；只有确认命中原目标／后代的点可替换

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-click-boundaries-20261022.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `37cbc6154e33649e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/control/windows-click-boundaries-20261022.zh-CN.md)

[同月目录](INDEX.md)
