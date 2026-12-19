---
topics: ["window-observation"]
relations:
  related: ["I_20261125_cua-0061-appstore-offviewport-verbose", "I_20261125_cua-0062-appstore-same-item-multiobjects", "I_20261125_cua-0063-vscode-filetree-redundancy", "I_20261125_cua-0064-appstore-scope-metadata-noise", "I_20261125_cua-0065-activitymonitor-per-cell-row-repetition", "I_20261125_cua-0363-obsidian-standalone-zwsp-noise", "I_20261125_cua-0364-tencent-render-internal-fields"]
sources: ["cua-docs:accessibility-rendering-remaining-gaps-20261125.zh-CN.md"]
---

# [macOS] macOS 无障碍渲染尚存的展示缺口

研发或验收记录。日期 2026-11-25 采用来源标明的日期。

2026-11-25 核对的是 ax-rendering-pipeline 工作树（基底 a19049da）通过公开 SDK 实际加载的 Rust 渲染器，扩展 SHA-256 为 dd59bfb13f2056decbbd0a56c776cb97a99dc9e5c90b2865d17022eb7ceb4c30。重新渲染 13 份冻结 AX 输入，逐份正文均与 11 月 24 日验收版相同。另外从本机 SDK 后台只读 App Store、系统设置、访达、Code、地图和腾讯会议。Code 本次没有返回完整树，腾讯会议这次打开的窗口也不是预定表单，这两个场景使用冻结资料。此次没有执行写操作或比较模型完成率。

11:03 的 App Store 记录同时保留了原始 AX、模型收到的文字和窗口截图。截图中的 Discover 页左侧有导航，右侧是「Mac essentials」以及其下两张推荐卡。返回的主要文字块为 171 行、11,361 字符，其中商品 98–116、140–158、178–196 各展开 19 条。全部都属于正文末尾报告的窗外范围 82–215。逐行统计共 5,155 字符（含缩进，不含行尾），约占整个文字块的 45%。以相同商品文案及出现次数核对原始 AX，这 57 项均为 AXButton 且 AXEnabled 为 false。文案里的 Get 不代表单独可用的获取按钮。

## 验证及边界

现有证据支持把新增工作优先放在默认正文的空间组织。尚无跨项目、同任务的实验证明纯 AX 展示已经达到上限。活动监视器同行重复打印行号，只要有可靠的原生行列索引就可改善；Skim 翻页时同一标题从视口外进入视口，判断这一变化则需要视口或等价的原生可见性事实。两类问题应分别归因。

决定阅读结构。 窗口、浮层和滚动区先划定作用域。在各范围内利用对齐、间距、重复排列与阅读方向识别栏、条目、字段和值。每组展示内容保留对应的 AX 源编号。几何联系含糊时可以并排展示；将文字认定为控件的标签、将动作认定为某一对象，则需要额外的关系或动作证据。

原件涉及 首屏和离屏内容、一项内容与多个原生对象、状态与观察范围、实验顺序与判据、几何信息在下一轮中的职责（待验证）。

原件 `cua-docs:accessibility-rendering-remaining-gaps-20261125.zh-CN.md`。 内容摘要 `caf74ea7449e43ef`。

[相关 · App Store 离屏商品占默认正文约 45%](../../../issues/2026/11/I_20261125_cua-0061-appstore-offviewport-verbose.md) · [相关 · App Store 同一导航项因多个原生对象重复展示](../../../issues/2026/11/I_20261125_cua-0062-appstore-same-item-multiobjects.md) · [相关 · VS Code 文件树重复文件名、路径与层级](../../../issues/2026/11/I_20261125_cua-0063-vscode-filetree-redundancy.md) · [同月目录](INDEX.md)
