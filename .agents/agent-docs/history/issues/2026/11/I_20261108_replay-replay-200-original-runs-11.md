---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#11"]
---

# D11-012 原题未通过 · 到时限

200 项回放的历史复盘。按来源文件或批次日期登记。

到时限。两张位图仍是矩形，无 clipPath 或 mask，临时圆节点无半径或模糊，磁盘未保存

C1 未过 剪切结果中位图被圆形硬边裁剪，边缘锐利无过渡。

C2 未过 蒙版结果中位图边缘呈羽化渐变，且蒙版对象带有模糊效果。

C3 未过 两个结果对象类型可区分：一个含 clipPath，另一个含 mask 引用。

来源 `cua_issues:historical/replay-200-original-runs.md#11`。

[同月目录](INDEX.md)
