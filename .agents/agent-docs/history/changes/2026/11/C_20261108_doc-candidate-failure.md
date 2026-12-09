---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d12-012-native-map-refresh/live-ab-001/candidate-failure.zh-CN.md"]
---

# 首次实机候选的自动观察失败

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

基线 6ce0a61 的独立冷启动复现了原 D12-012 e5。Music 的包络按钮只执行一次。公开 Window 2 首次为 AX-only、原生 root 3，原生 req34 拿到 CG4963、报告 scope changed。随后 req37 证明同一窗口变为 native。公开交付一张历史图，构造原点位失败，未发任何鼠标动作。

签名驱动相同的候选 039127a 同样只派发一次打开包络。公开回复在写后观察段明确报告 Related observation [unavailable] 与 '<' not supported between instances of 'NoneType' and 'int'，随后正常返回脚本显式读取的主窗。候选未交付包络窗口截图，坐标可用性条件未达到。原来以为是图片数量异常的验收器拒绝，来自此实际产品失败。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d12-012-native-map-refresh/live-ab-001/candidate-failure.zh-CN.md`。 内容摘要 `5d7a01b0daa0b23a`。

[同月目录](INDEX.md)
