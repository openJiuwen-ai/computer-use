---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/spatial-ui-to-text-research-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 从二维界面到文字观察：空间布局与无障碍语义调研

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

建议方向是：保留原生语义事实与操作引用，以区域、记录和控件组织正文，用少量明确的空间关系补足语义树；字符网格作为可选视图进行对照实验。 这是结合下述证据形成的项目建议，尚未证实为所有模型和应用上的最优格式。

这个问题需要分别回答：

## 机制与选择

已核查 renderer.js：先按视觉 Y 位置组行，再按 X 排列、填空格，给交互对象附编号。碰撞时向后追加，优先保留文字；同时输出元素映射和 semantic JSON。它把格式化后的字符串长度计入游标，并在部分表格采集中截取 200 字符，因此不能将其视为全链路无损方案。固定源码。

项目推论：可借鉴编号、几何和文字分离，以及网格／结构共享源数据。README 的 KB 或截图 MB 对比不能替代模型 token 与任务成功率；长标签不截断时也可能改变间距，保留文字与保留原布局需要分别验收。

## 验证及边界

源码克隆到忽略目录 .artifacts/research/spatial-ui-text-20261022/repositories/，清单为 sources.json；不进入项目运行依赖。

TextWeb · ed9cdc2b1a974f776358bdd3761d395d59acc0ba · src/renderer.js 的组行、坐标转字符列、碰撞、引用及 semantic 输出；运行五组纯函数探查

原件 `cua-programmatic-toolkit:docs/research/observation/spatial-ui-to-text-research-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `cc2518041e69ab8b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/observation/spatial-ui-to-text-research-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
