---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE04-STATE-01-inkscape-zero-height-partial-scene.md"]
---

# DIVERSE04-STATE-01：partial-card 矩形缺失 height，几何复验场景无效

原始问题快照 `DIVERSE04-STATE-01-inkscape-zero-height-partial-scene`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：任务材料；归因证据：已确认。

原partial-card实文件rect缺height且无CSS补偿，无法作为正常可见矩形几何变换初态；该轮XML不变不能证明SDK尺寸写入缺陷。早期有效seed的字符失败仍属145。


## 定位或复核

状态：确认该几何场景无效，待干净初态复验；属性删除来源未归因。

只读独立核对 development-03 的 tasks/D11-013/agent/work/partial-card.svg：SHA256 5ccd95669369e3a85d8384e3a1e41744f738d0cc559e66b182811faf521911fd。唯一 rect#background-rect 属性为x=0、y=0、width=148、fill=#e9f0f6，无height、无inline style，也无style元素提供CSS height。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE04-STATE-01-inkscape-zero-height-partial-scene.md`。

[同月目录](INDEX.md)
