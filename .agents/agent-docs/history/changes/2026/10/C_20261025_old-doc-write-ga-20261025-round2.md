---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/write-ga-20261025-round2.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# 本机写入 GA 续验（2026-10-25）

研发或验收记录。日期 2026-10-25 采用来源文件或批次日期。

v14批量读取和v15惰性fallback均未证明净改善，没有采用。新的切入点是原生键盘路线的dispatch范围查询：原候选来源与范围事实仍实时采集，但合格的普通窗口不再为每个字符构造展示目录、匹配全部WindowServer窗口、登记公开引用及补充标题／文档URI。它复用原Reader中的同一采集组合点，普通观察路径的查询和引用顺序保持，不另建读取流程。

第一版只适用于本次确已选择的process／local／noObservedWeb、无元素／within／actuator／receiver约束、原工作根和实际键盘surface相同、原AX对象及精确native ID对应的普通AXWindow。原inputWindow、声明窗口捕获、focus ancestry、AXSheets和children探查均保留；最终receiver仍独立重新查询，既有mapping结果另与原ID比较。私有临时key不登记公开元素；无关辅助窗口的未知parent／AXModal不会自动增加阻挡。遇到已知modal或范围确需补证时，由原父Gate转到完整查询，此execute后续每次仍完整fresh查询，不缓存授权、重置预算或重放文字。

## 机制与选择

将多个普通字符合为一个Unicode事件 · 不采用。Apple仅说明可覆盖事件字符串，也明确框架可能忽略它；固定Chromium实现逐grapheme，不支持以其名义合并20个ASCII字符。还会改变当前逐scalar的中途移焦停止粒度。离线依据 unicode-chunk-feasibility/。

scope与最终receiver共享窗口声明的负面membership · 不采用。scope之后同一focus对象可被provider提升为新独立声明根；只重读focus／parent而复用旧负面列表会漏掉当前最后一次AXWindows能发现的范围变化。没有跨字符或await不能排除此变化。

## 验证及边界

在旧失败相同 HTML 文件的新自有 Chrome 窗口中，原非空单行元素执行一次完整替换 R2-PROJECT-中文🙂_31。旧 AX 对象已不存在，本次不声称恢复了旧对象。默认 156d、strict shared／assist=0：

项目只选择 OBJECT／native_text_edit，execute516 约 98.66 毫秒，无准备及文字键序列；源码在复验原对象合同后仅设置一次 AXValue，没有效果未知后的换路重放。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/write-ga-20261025-round2.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `3d66d80b34be2657`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/release/write-ga-20261025-round2.zh-CN.md)

[同月目录](INDEX.md)
