# 点击、文字、拖动及滚动 · 2026-12 · 第 4 页 · 2026-12-01 至 2026-12-07

| 日期 | 类型 | 档案 |
| --- | --- | --- |
| 2026-12-07 | 问题 | [\[macOS\] D12-011-background-menu-document-context · REAPER 后台窗口有 126 个直接 AX 子项，旧版在接收者已确认时仍强制解析文档，超过 64 项上限后零派发。候选版保留已确认的接收者，原设置和操作列表各一次后台点击打开，前台不变。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-011-background-menu-document-context.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-003-audacity-selection-digit-click · 点击 Audacity 选区的秒位元素返回 AX -25200 和效果未知，复读后焦点仍在音轨。定向坐标点击同一秒位后，按键成功写入 3–4 秒选区。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-003-audacity-selection-digit-click.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-073-blender-popup-click-and-file-input · 正确坐标的两个弹出控件点击返回已派发。UV 菜单未触发 Smart UV Project，边距字段也未进入编辑。导出路径字段经过点击、粘贴和回车仍保持原路径。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-073-blender-popup-click-and-file-input.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-066-completion-popup-modal-refusal · Scribus 文件面板的路径补全项可读，按元素点击被原模态面板挡住，实际派发为零。在同一面板用方向键选择同一文件、回车确认，即可生成工程及 PDF。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-066-completion-popup-modal-refusal.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-024-canvas-tool-transition · 参考窗口曾报告吸管已选中，但工具选项仍显示画笔，随后一次点击在原坐标画出了黑点。撤销后，通过窗口定向快捷键选吸管，等工具选项明确切换，同一坐标取到 RGB(0,0,255)。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-024-canvas-tool-transition.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-011-save-dialog-return · Inkscape 保存对话框中，文件名写入后已经读回，定向 Return 因接收上下文未就绪而未发送。随后点击同一窗口的保存按钮完成任务。键盘路线仍需独立复验。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-011-save-dialog-return.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-011-directed-xml-row · Inkscape 定向点击曾折叠目标子行的父行。GTK 收到了正确的点击坐标，但沿用了上一次停留在父行箭头的悬停状态。定向点击现先更新窗口内指针位置，再校验接收者并派发一次点击。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-011-directed-xml-row.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-008-gimp-blend-popup-dispatched-without-effect · GIMP 2.10.38 的混合模式菜单中，同一 Overlay 项、同一观察像素分别试了定向和显式全局点击。定向回执显示已派发，菜单关闭后仍为 Normal。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-008-gimp-blend-popup-dispatched-without-e.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-004-gimp-jpeg-real-pointer-differential · JPEG 确认窗由独立的 file-jpeg 子进程承载。定向点击的按下和松开到达该进程的正确窗口及按钮中心，真实指针在窗外时弹窗未关闭，输出为空。同一弹窗同一点一次全局点击完成导出。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-004-gimp-jpeg-real-pointer-differential.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-recurrence-apply · 日历的检查器显示每两周重复和已写入的结束次数，随后执行应用。独立导出仍只有一条定时日程，且无 RRULE。当前只确认写入读回和实际保存有差距，仍需区分表单提交与输入机制。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-recurrence-apply.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-date-editor-targeted-click · 对日历日程的日期行，AXPress 和定向鼠标回报已派发，日期编辑区仍未展开；同一位置的显式全局点击展开了编辑区。再读时可见每两周重复，最终导出只有一个事件且没有 RRULE。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-date-editor-targeted-click.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-closed-modal-revalidation · 长会话在文件面板关闭后，主窗口上的本地日历菜单点击被旧模态引用挡住，回执确认零派发。单独复现打开并关闭导出面板时，主窗口相同位置可以定向打开菜单。原长链的触发条件待缩小。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-closed-modal-revalidation.md) |
| 2026-12-07 | 问题 | [\[macOS\] D03-065-checkbox-exposed-hit · Zotero 标签复选框的元素点击被误拒，改用窗口内坐标便生效。中心和常规采样点都落在有独立 AXPress 的标签文字上。原控件在文字之外仍有可直接命中的区域。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d03-065-checkbox-exposed-hit.md) |
| 2026-12-07 | 问题 | [\[macOS\] D03-022-bookmark-popup-lifetime · 首次新建书签后，弹窗旧引用返回 stale_target，输入未派发。重读发现该页已成为书签，重新打开编辑弹窗后完成归档。当前证据保留这次状态变化，不将它归为 SDK 误拒。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d03-022-bookmark-popup-lifetime.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-089-voiceover-welcome-effect · 首次启用旁白先出现欢迎窗。点击「使用旁白」返回 AX 无法完成和效果未知。等待并核验旁白进程启动后，原调用的效果得到确认，转子随后依次到达 Results 和 Notes。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-089-voiceover-welcome-effect.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-054-parent-publication · 主窗口树中重复展示的浮层元素现按观察时确认的子窗口派发。原公开点击一次生效。浮层关闭后，同一引用返回 stale_target，实际输入为零。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-054-parent-publication.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-004-dependent-toggle-observation · 一次元素点击同时启用增强对比度与降低透明度。独立运行的窗口收到实时通知并出现视觉变化。后者的 AX 开关呈选中且不可直接编辑，验收脚本已识别此状态，运行结果和复原均独立读回。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-004-dependent-toggle-observation.md) |
| 2026-12-07 | 问题 | [\[macOS\] Cura 原生打开面板的路径粘贴已派发却保持原值 · 复验](../../../../issues/2026/12/I_20261207_cua-0435-verification.md) |
| 2026-12-07 | 问题 | [\[macOS\] Inkscape 定向点击 XML 子行误折叠父行 · 复验](../../../../issues/2026/12/I_20261207_cua-0393-verification.md) |
| 2026-12-04 13:07 | 特性 | [\[macOS\] SDK · feat(macos): 在指定图形会话执行前台输入](../../../../features/2026/12/F_20261204_1307_computer-use-4447083875d6.md) |
| 2026-12-04 | 设计 | [\[macOS\] macOS 双桌面的输入路线与模块边界](../../../../designs/2026/12/D-20261204-doc-input-routes.md) |
| 2026-12-03 20:39 | 特性 | [\[Linux\] SDK · feat: 在首次按下前恢复 X11 原窗口坐标点击](../../../../features/2026/12/F_20261203_2039_computer-use-a1cfa464a2f9.md) |
| 2026-12-03 18:56 | 特性 | [\[macOS\] SDK · feat: 补齐 macOS 后台输入与接收者的原生全量回归](../../../../features/2026/12/F_20261203_1856_computer-use-a3c237f7d4dd.md) |
| 2026-12-03 17:48 | 修改 | [\[macOS\] 公共 !65 · feat: 补齐 macOS 后台输入和窗口接收者的原生回归](../../../../changes/2026/12/C_20261203_1748_public-pr-65.md) |
| 2026-12-02 17:54 | 修改 | [SDK · merge: sync Decisions with public drag and sharing regressions](../../../../changes/2026/12/C_20261202_1754_computer-use-7f36b9d0edd2.md) |
| 2026-12-02 17:53 | 修改 | [公共 !54 · 补充分段拖动与共享附窗采集回归覆盖](../../../../changes/2026/12/C_20261202_1753_public-pr-54.md) |
| 2026-12-02 17:53 | 修改 | [SDK · 补充分段拖动与共享附窗采集回归覆盖](../../../../changes/2026/12/C_20261202_1753_computer-use-187fdebedc2c.md) |
| 2026-12-02 16:59 | 修复 | [\[macOS\] 公共 !51 · fix(macos): 支持拖动中截图纠偏并修复共享附窗采集](../../../../bugfix/2026/12/B_20261202_1659_public-pr-51.md) |
| 2026-12-02 16:59 | 修复 | [\[macOS\] SDK · fix(macos): 支持拖动中截图纠偏并修复共享附窗采集](../../../../bugfix/2026/12/B_20261202_1659_computer-use-510b43c369f2.md) |
| 2026-12-02 16:34 | 特性 | [\[macOS\] SDK · feat: 共享 macOS 窗口采集并协调后台输入的实际接收者](../../../../features/2026/12/F_20261202_1634_computer-use-26dd43b1ca74.md) |
| 2026-12-02 12:19 | 修复 | [\[macOS\] SDK · fix(macos): preserve clicks on retained standalone cell captions 等 2 项](../../../../bugfix/2026/12/B_20261202_1219_computer-use-5e3e45feee6c.md) |
| 2026-12-02 | 设计 | [\[macOS\] macOS 输入接收者、误拒绝与首次点击](../../../../designs/2026/12/D-20261202-doc-receiver-binding-and-gesture-continuity-20261202.md) |
| 2026-12-02 | 设计 | [GIMP 的 Replace 点击为何没有触发](../../../../designs/2026/12/D-20261202-doc-gimp-replace-quartz-routing-20261202.md) |
| 2026-12-01 20:46 | 修复 | [SDK · fix: resolve drag feedback CodeCheck findings](../../../../bugfix/2026/12/B_20261201_2046_computer-use-1426e12ab83a.md) |
| 2026-12-01 20:20 | 修复 | [\[macOS\] 公共 !52 · fix(macos): 支持拖动中截图纠偏并修复共享附窗采集](../../../../bugfix/2026/12/B_20261201_2020_public-pr-52.md) |
| 2026-12-01 19:58 | 问题 | [公共 #19 · 滑块拖动类操作优化](../../../../issues/2026/12/I_20261201_1958_public-issue-19.md) |
| 2026-12-01 19:52 | 特性 | [\[macOS\] 公共 !48 · feat: 按实际接收者派发 macOS 后台输入并归还前台](../../../../features/2026/12/F_20261201_1952_public-pr-48.md) |
| 2026-12-01 19:52 | 特性 | [\[macOS\] SDK · feat: 按实际接收者派发 macOS 后台输入并归还前台](../../../../features/2026/12/F_20261201_1952_computer-use-3b31b8dd7c7a.md) |
| 2026-12-01 19:07 | 修复 | [SDK · feat: 修复原目标仍可点击时的定向点击误拒绝](../../../../bugfix/2026/12/B_20261201_1907_computer-use-9eec51b71c87.md) |
| 2026-12-01 16:17 | 特性 | [公共 !49 · feat: 完善 Windows、Linux 驱动与 macOS 后台输入基础](../../../../features/2026/12/F_20261201_1617_public-pr-49.md) |
| 2026-12-01 16:17 | 特性 | [SDK · feat: 完善 Windows、Linux 驱动与 macOS 后台输入基础](../../../../features/2026/12/F_20261201_1617_computer-use-45fa55c43984.md) |
| 2026-12-01 | 设计 | [应用特判与输入接收者审计](../../../../designs/2026/12/D-20261201-doc-app-assumption-audit.md) |

[上一级索引](INDEX.md)
