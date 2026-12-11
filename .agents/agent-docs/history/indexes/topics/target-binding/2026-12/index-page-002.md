# 目标身份、接收者与误拒绝 · 2026-12 · 第 2 页 · 2026-12-01 至 2026-12-08

| 日期 | 类型 | 档案 |
| --- | --- | --- |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · GIMP 的独立控制台仍存活却被 SDK 报为关闭](../../../../bugfix/2026/12/B_20261208_cua-0426-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Audacity 旧普通模态关闭后仍阻塞新导出窗口](../../../../bugfix/2026/12/B_20261208_cua-0422-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · GitHub Desktop 的 1×1 差异复选框被普通点击误拒](../../../../bugfix/2026/12/B_20261208_cua-0401-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Chrome 主树授权按钮被绑定到父窗口而非确认的权限弹窗](../../../../bugfix/2026/12/B_20261208_cua-0385-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Chrome 权限弹窗元素误用自身窗口采样父文档证据](../../../../bugfix/2026/12/B_20261208_cua-0384-repair.md) |
| 2026-12-07 23:54 | 问题 | [\[macOS\] GitHub Desktop 的 1×1 差异复选框被普通点击误拒](../../../../issues/2026/12/I_20261207_2354_cua-0401-d13-029-toggle-press-false-refusal.md) |
| 2026-12-07 21:08 | 问题 | [\[macOS\] Chrome 主树授权按钮被绑定到父窗口而非确认的权限弹窗](../../../../issues/2026/12/I_20261207_2108_cua-0385-d01-054-parent-publication.md) |
| 2026-12-07 21:00 | 问题 | [\[macOS\] Chrome 权限弹窗元素误用自身窗口采样父文档证据](../../../../issues/2026/12/I_20261207_2100_cua-0384-d01-054-document-witness.md) |
| 2026-12-07 | 问题 | [\[macOS\] D15-066-cura-save-panel-delivery · Cura 批量切片后，后台另存面板拒绝定向「前往文件夹」。确认原面板在前台后，一次显式全局快捷键打开路径框，最终保存并验证包内 G-code。仍需单独核对后台面板是否具备本次快捷键的真实接收者。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d15-066-cura-save-panel-delivery.md) |
| 2026-12-07 | 问题 | [\[macOS\] D15-056-qgis-layer-element-right-click · Qt 树控件查询同一行时会重新构造 AX 引用。旧版把不同引用直接判成其他控件，导致两条 QGIS 图层链的右键误拒。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d15-056-qgis-layer-element-right-click.md) |
| 2026-12-07 | 问题 | [\[macOS\] D15-009-tree-row-click-no-selection · 模型树 mesh 元素收到已派发回执，导出按钮仍不可用；随后定向点击该行在截图中的文字位置，导出按钮变为可用。需用同矩形、同焦点初态对比实际事件接收者。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d15-009-tree-row-click-no-selection.md) |
| 2026-12-07 | 问题 | [\[macOS\] D13-029-toggle-press-false-refusal · GitHub Desktop 第二处改动的无障碍复选框尺寸为 1×1。原版普通点击因鼠标命中容器且策略排除 AXPress 而误拒。同一元素的显式 AXPress 成功，实际部分提交仅包含第一处修改。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d13-029-toggle-press-false-refusal.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-011-background-menu-document-context · REAPER 后台窗口有 126 个直接 AX 子项，旧版在接收者已确认时仍强制解析文档，超过 64 项上限后零派发。候选版保留已确认的接收者，原设置和操作列表各一次后台点击打开，前台不变。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-011-background-menu-document-context.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-003-retained-ordinary-modal-replacement · Audacity 的导出方式窗口关闭后，旧 AX 引用已失效，WindowServer 仍保留一个已移出屏幕且无原生父窗口的对象。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-003-retained-ordinary-modal-replacement.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-066-completion-popup-modal-refusal · Scribus 文件面板的路径补全项可读，按元素点击被原模态面板挡住，实际派发为零。在同一面板用方向键选择同一文件、回车确认，即可生成工程及 PDF。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-066-completion-popup-modal-refusal.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-011-directed-xml-row · Inkscape 定向点击曾折叠目标子行的父行。GTK 收到了正确的点击坐标，但沿用了上一次停留在父行箭头的悬停状态。定向点击现先更新窗口内指针位置，再校验接收者并派发一次点击。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-011-directed-xml-row.md) |
| 2026-12-07 | 问题 | [\[macOS\] D06-058-localized-pages-window-discovery · Pages 测试器原先只按英文应用名查找文档，在这台 Mac 上未定位中文名「Pages文稿」的窗口。补上本地名称并绑定本次唯一文档后，后台三次操作导出两页 PDF，源文档保持打开且文件摘要一致。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d06-058-localized-pages-window-discovery.md) |
| 2026-12-07 | 问题 | [\[macOS\] D03-065-checkbox-exposed-hit · Zotero 标签复选框的元素点击被误拒，改用窗口内坐标便生效。中心和常规采样点都落在有独立 AXPress 的标签文字上。原控件在文字之外仍有可直接命中的区域。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d03-065-checkbox-exposed-hit.md) |
| 2026-12-07 | 问题 | [\[macOS\] D03-022-bookmark-popup-lifetime · 首次新建书签后，弹窗旧引用返回 stale_target，输入未派发。重读发现该页已成为书签，重新打开编辑弹窗后完成归档。当前证据保留这次状态变化，不将它归为 SDK 误拒。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d03-022-bookmark-popup-lifetime.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-054-parent-publication · 主窗口树中重复展示的浮层元素现按观察时确认的子窗口派发。原公开点击一次生效。浮层关闭后，同一引用返回 stale_target，实际输入为零。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-054-parent-publication.md) |
| 2026-12-03 18:56 | 特性 | [\[macOS\] SDK · feat: 补齐 macOS 后台输入与接收者的原生全量回归](../../../../features/2026/12/F_20261203_1856_computer-use-a3c237f7d4dd.md) |
| 2026-12-03 17:56 | 修改 | [公共 !66 · feat: 补齐无障碍观察、元素绑定与显示压缩的全量回归](../../../../changes/2026/12/C_20261203_1756_public-pr-66.md) |
| 2026-12-03 17:48 | 修改 | [\[macOS\] 公共 !65 · feat: 补齐 macOS 后台输入和窗口接收者的原生回归](../../../../changes/2026/12/C_20261203_1748_public-pr-65.md) |
| 2026-12-02 16:34 | 特性 | [\[macOS\] SDK · feat: 共享 macOS 窗口采集并协调后台输入的实际接收者](../../../../features/2026/12/F_20261202_1634_computer-use-26dd43b1ca74.md) |
| 2026-12-02 12:19 | 修复 | [\[macOS\] SDK · fix(macos): preserve clicks on retained standalone cell captions 等 2 项](../../../../bugfix/2026/12/B_20261202_1219_computer-use-5e3e45feee6c.md) |
| 2026-12-02 | 设计 | [\[macOS\] macOS 输入接收者、误拒绝与首次点击](../../../../designs/2026/12/D-20261202-doc-receiver-binding-and-gesture-continuity-20261202.md) |
| 2026-12-01 19:52 | 特性 | [\[macOS\] 公共 !48 · feat: 按实际接收者派发 macOS 后台输入并归还前台](../../../../features/2026/12/F_20261201_1952_public-pr-48.md) |
| 2026-12-01 19:52 | 特性 | [\[macOS\] SDK · feat: 按实际接收者派发 macOS 后台输入并归还前台](../../../../features/2026/12/F_20261201_1952_computer-use-3b31b8dd7c7a.md) |
| 2026-12-01 19:07 | 修复 | [SDK · feat: 修复原目标仍可点击时的定向点击误拒绝](../../../../bugfix/2026/12/B_20261201_1907_computer-use-9eec51b71c87.md) |
| 2026-12-01 00:24 | 特性 | [\[macOS\] SDK · feat: bind macOS background input and activity to the original receiver](../../../../features/2026/12/F_20261201_0024_computer-use-0a5064ca66d4.md) |
| 2026-12-01 00:15 | 特性 | [\[macOS\] SDK · feat: bind macOS background input and activity to the original receiver 等 3 项](../../../../features/2026/12/F_20261201_0015_computer-use-e82002b7fafc.md) |
| 2026-12-01 00:15 | 特性 | [SDK · feat: unify SDK target resolution, execution recovery and agent receipts 等 3 项](../../../../features/2026/12/F_20261201_0015_computer-use-ca045e3d3759.md) |
| 2026-12-01 | 设计 | [应用特判与输入接收者审计](../../../../designs/2026/12/D-20261201-doc-app-assumption-audit.md) |

[上一级索引](INDEX.md)
