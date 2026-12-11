---
topics: ["input-routing"]
sources: ["cua-docs:geo-a11y-compress/notes-parent-cell-click-codex-cua-20261125.zh-CN.md"]
---

# 备忘录父子控件点击对照 · 2026-11-25

研发或验收记录。日期 2026-11-25 采用来源文件或批次日期。

优先改 macOS 元素单击的窗口定向鼠标路线。模型已经选定外层对象时，保留原绑定。对同一窗口内已识别为同一选择项的可见落点，允许命中文本、包装层或同范围的内容单元格，并把普通单击派发给原窗口。几何提供候选点，原生父链和控件语义解释这个点属于谁。

内嵌按钮、链接、复选框、另一个单元格的独立操作区和遮挡弹层都要分别验证。可以先在原目标上找另一个合适落点。单凭矩形相交或“含于同一行”无法证明点击含义相同；同样，存在与普通点击无关的菜单动作也无法证明这是独立的普通点击目标。

## 机制与选择

JS 的 macOS click 绑定把 element_index 映射为 elementIndex 发给原生服务，坐标字段独立传递。本次三次带收件端监听的请求都只指定了索引。本机 JS 绑定

读取实际运行的 SkyComputerUseService（版本 26.1119.1002056，arm64，SHA-256 4e7ccc89d53689cf4439203bab61fcd86b5fe6f9177aeecb65c06542ae6a5427）。本机构建的 UIElementProtocol.click 在 0x1007c590c、0x1007c59b0 依次引用 Pick、Press。模拟点击路径含 clickablePoint()，并在 0x1007c6954 调用 target(forMouseEventAt:axWindowAtPoint:axElementAtPoint:)。在交替点击笔记外层的被动采样中也采到了该目标解析函数。

## 验证及边界

在 codex/ax-rendering-pipeline 工作树实施，修改前的原生源码为 a19049da。使用本工作树的 macOS SwiftPM release 裸驱动，SDK 会话关闭全局输入。验证分两层。

笔记的普通 SDK 操作。 修复前，四条真实笔记的列表中，模型可见的第二个外层单元格是 29。从第一条选中开始，调用 app.element(29).click() 被拒绝，显式读取仍是第一条选中。修复沿实时 AX 父链识别同窗、同一行单元格里的被动内容。嵌套单元格还要与外层等框。保留原目标和定向鼠标的最终命中检查。命中行内按钮时，其余候选点仍可参与选择。命中判断

原件 `cua-docs:geo-a11y-compress/notes-parent-cell-click-codex-cua-20261125.zh-CN.md`。 内容摘要 `3eda7f3017a45d56`。

[同月目录](INDEX.md)
