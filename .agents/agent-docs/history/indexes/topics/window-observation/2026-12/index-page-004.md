# 窗口、无障碍树、图像与观察 · 2026-12 · 第 4 页 · 2026-12-01 至 2026-12-07

| 日期 | 类型 | 档案 |
| --- | --- | --- |
| 2026-12-07 | 问题 | [\[macOS\] D13-025-menu-command-tracking · GitHub Desktop 的「New Branch」菜单已读到。点击进入菜单追踪时，真实指针位于菜单项之外，SDK 收起菜单且未派发命令。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d13-025-menu-command-tracking.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-038-insufficient-workspace-storage · Blender 第一次对照渲染已经派发，但磁盘写满导致 PNG 截断和自动回执保存失败。释放已核实的重复下载缓存后保留原回执，重新生成有效对照和最终图，独立读取场景确认正确的色彩设置。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-038-insufficient-workspace-storage.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-034-D12-036-click-latency · Blender 三次窗口定向点击均生效，单次公开调用 6.90 至 7.07 秒。原生执行中每次都有 11 次窗口无障碍边界取样，合计 3.10 至 3.16 秒。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-034-d12-036-click-latency.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-026-project-settings-menu-foreground · 同一 Project Settings 菜单项后台 click 和显式 AXPress 均在准备阶段被拒绝，均无派发。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-026-project-settings-menu-foreground.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-015-render-file-preview · REAPER 的「3 files」预览按钮收到 AXPress 已派发回执，随后的树和窗口目录只读到第一个输出文件。渲染命令一次完成三个文件，独立验收均正确。预览菜单的实际呈现和可观察性仍需对照。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-015-render-file-preview.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-011-render-truncated-and-evidence-write-failed · 候选版的原任务复测先完成三份录音和工程保存，首次导出受磁盘空间不足影响，实际只能读到 6.037 秒。保留截断文件和三份录音，释放测试缓存后从未修改的工程仅重新导出，验收通过。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-011-render-truncated-and-evidence-write-f.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-011-background-menu-document-context · REAPER 后台窗口有 126 个直接 AX 子项，旧版在接收者已确认时仍强制解析文档，超过 64 项上限后零派发。候选版保留已确认的接收者，原设置和操作列表各一次后台点击打开，前台不变。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-011-background-menu-document-context.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-003-retained-ordinary-modal-replacement · Audacity 的导出方式窗口关闭后，旧 AX 引用已失效，WindowServer 仍保留一个已移出屏幕且无原生父窗口的对象。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-003-retained-ordinary-modal-replacement.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-003-audacity-selection-digit-click · 点击 Audacity 选区的秒位元素返回 AX -25200 和效果未知，复读后焦点仍在音轨。定向坐标点击同一秒位后，按键成功写入 3–4 秒选区。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-003-audacity-selection-digit-click.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-073-native-only-window-reported-closed · GIMP 的独立 Python 控制台在 WindowServer 中仍然存在并可截图，AX 窗口和焦点查询无法完成。旧版把缺少 AX 根窗口误报为关闭。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-073-native-only-window-reported-closed.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-073-blender-popup-click-and-file-input · 正确坐标的两个弹出控件点击返回已派发。UV 菜单未触发 Smart UV Project，边距字段也未进入编辑。导出路径字段经过点击、粘贴和回车仍保持原路径。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-073-blender-popup-click-and-file-input.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-066-completion-popup-modal-refusal · Scribus 文件面板的路径补全项可读，按元素点击被原模态面板挡住，实际派发为零。在同一面板用方向键选择同一文件、回车确认，即可生成工程及 PDF。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-066-completion-popup-modal-refusal.md) |
| 2026-12-07 | 问题 | [\[macOS\] D11-008-gimp-blend-popup-dispatched-without-effect · GIMP 2.10.38 的混合模式菜单中，同一 Overlay 项、同一观察像素分别试了定向和显式全局点击。定向回执显示已派发，菜单关闭后仍为 Normal。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d11-008-gimp-blend-popup-dispatched-without-e.md) |
| 2026-12-07 | 问题 | [\[macOS\] D06-058-localized-pages-window-discovery · Pages 测试器原先只按英文应用名查找文档，在这台 Mac 上未定位中文名「Pages文稿」的窗口。补上本地名称并绑定本次唯一文档后，后台三次操作导出两页 PDF，源文档保持打开且文件摘要一致。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d06-058-localized-pages-window-discovery.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-020-calendar-provider-initial-state · 空白区的新建命令沿用当前 iCloud 账户，创建了一个空占位日历。执行前停止导入，清理后重启校验应用界面、原生无障碍和日历脚本接口，均无该条目。该题仍需隔离的本地日历初态。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-020-calendar-provider-initial-state.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-menu-ancestor-identifier · 日历的导出菜单和 Fiji 的 Properties 菜单都因父菜单项的 AXIdentifier 变化而在派发前拒绝。日历的同一原生菜单项通过 AXPress 打开了对应的本地导出面板。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-menu-ancestor-identifier.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-date-editor-targeted-click · 对日历日程的日期行，AXPress 和定向鼠标回报已派发，日期编辑区仍未展开；同一位置的显式全局点击展开了编辑区。再读时可见每两周重复，最终导出只有一个事件且没有 RRULE。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-date-editor-targeted-click.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-closed-modal-revalidation · 长会话在文件面板关闭后，主窗口上的本地日历菜单点击被旧模态引用挡住，回执确认零派发。单独复现打开并关闭导出面板时，主窗口相同位置可以定向打开菜单。原长链的触发条件待缩小。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-closed-modal-revalidation.md) |
| 2026-12-07 | 问题 | [\[macOS\] D03-065-checkbox-exposed-hit · Zotero 标签复选框的元素点击被误拒，改用窗口内坐标便生效。中心和常规采样点都落在有独立 AXPress 的标签文字上。原控件在文字之外仍有可直接命中的区域。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d03-065-checkbox-exposed-hit.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-089-voiceover-welcome-effect · 首次启用旁白先出现欢迎窗。点击「使用旁白」返回 AX 无法完成和效果未知。等待并核验旁白进程启动后，原调用的效果得到确认，转子随后依次到达 Results 和 Notes。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-089-voiceover-welcome-effect.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-054-parent-publication · 主窗口树中重复展示的浮层元素现按观察时确认的子窗口派发。原公开点击一次生效。浮层关闭后，同一引用返回 stale_target，实际输入为零。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-054-parent-publication.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-054-document-witness · 权限浮层控件的 AXWindow 属于另一原生窗口。现有修复会从原窗口采样继承的文档证据，并保留可证实的同窗口代理更新。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-054-document-witness.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-004-dependent-toggle-observation · 一次元素点击同时启用增强对比度与降低透明度。独立运行的窗口收到实时通知并出现视觉变化。后者的 AX 开关呈选中且不可直接编辑，验收脚本已识别此状态，运行结果和复原均独立读回。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-004-dependent-toggle-observation.md) |
| 2026-12-07 | 问题 | [\[Linux\] Linux D02-022 的书签后端文件包含正确路径，原有书签保持一致。实际侧栏显示因当前观察未展开而保留未知。书签读回](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-full-jogqdn-finding-4.md) |
| 2026-12-07 | 问题 | [\[macOS\] macOS Finder 的按名称查找在两次任务中无法建立唯一元素。D02-008 重新从当前观察取元素编号后通过，D02-007 通过另一轮导航验收。Finder 选区](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-full-jogqdn-finding-3.md) |
| 2026-12-07 | 问题 | [\[macOS\] macOS D03-052 的缩略图拖放回执为 dispatched。随后读取到的页序依然是 P1、P2、P3、P4，原操作未达到效果。拖放后的窗口](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-full-jogqdn-finding-1.md) |
| 2026-12-07 | 问题 | [\[macOS\] Cura QML Slice 的 AXPress 成功回报没有触发切片 · 复验](../../../../issues/2026/12/I_20261207_cua-0436-verification.md) |
| 2026-12-04 10:48 | 特性 | [\[Windows\] 公共 !59 · feat: OCR auto 模式在树完整时不使用ocr，避免信息干扰，并支持 Windows 独立桌面](../../../../features/2026/12/F_20261204_1048_public-pr-59.md) |
| 2026-12-04 10:48 | 特性 | [\[Windows\] SDK · feat: OCR auto 模式在树完整时不使用ocr，避免信息干扰，并支持 Windows 独立桌面](../../../../features/2026/12/F_20261204_1048_computer-use-bd1aacafe372.md) |
| 2026-12-03 18:51 | 特性 | [SDK · feat: 区分后台执行的核心 UT 与跨平台全量回归 等 6 项](../../../../features/2026/12/F_20261203_1851_computer-use-273a341b24ee.md) |
| 2026-12-03 17:56 | 修改 | [公共 !66 · feat: 补齐无障碍观察、元素绑定与显示压缩的全量回归](../../../../changes/2026/12/C_20261203_1756_public-pr-66.md) |
| 2026-12-03 17:49 | 特性 | [SDK · feat: 恢复无障碍引用、几何布局与差分的全量回归 等 2 项](../../../../features/2026/12/F_20261203_1749_computer-use-71c0a842ddd9.md) |
| 2026-12-02 18:44 | 修改 | [\[Windows\] SDK · refactor(windows): 用自研 ChildSession 宿主替换高重复 PS1，降低开源扫描重复率 等 2 项](../../../../changes/2026/12/C_20261202_1844_computer-use-d21dff71c755.md) |
| 2026-12-02 18:23 | 特性 | [\[Windows\] SDK · feat: OCR auto 与 off 同价，并支持 Windows 独立桌面](../../../../features/2026/12/F_20261202_1823_computer-use-dedf2d7e0ac2.md) |
| 2026-12-02 18:23 | 修复 | [\[Windows\] SDK · fix(windows): 消解独立桌面 codecheck 与 isolated UT](../../../../bugfix/2026/12/B_20261202_1823_computer-use-4723918caa5a.md) |
| 2026-12-02 16:59 | 修复 | [\[macOS\] 公共 !51 · fix(macos): 支持拖动中截图纠偏并修复共享附窗采集](../../../../bugfix/2026/12/B_20261202_1659_public-pr-51.md) |
| 2026-12-02 16:59 | 修复 | [\[macOS\] SDK · fix(macos): 支持拖动中截图纠偏并修复共享附窗采集](../../../../bugfix/2026/12/B_20261202_1659_computer-use-510b43c369f2.md) |
| 2026-12-02 16:48 | 修复 | [\[Windows\] SDK · fix(decisions): bind visual actions to their source windows and recover undispatched input](../../../../bugfix/2026/12/B_20261202_1648_computer-use-8a0726435597.md) |
| 2026-12-02 16:34 | 特性 | [SDK · feat: 支持 Linux X11 不同应用并行执行后台操作 等 2 项](../../../../features/2026/12/F_20261202_1634_computer-use-6ecf18b9d497.md) |
| 2026-12-02 15:31 | 特性 | [公共 !53 · feat: 无障碍观察压缩与diff优化](../../../../features/2026/12/F_20261202_1531_public-pr-53.md) |
| 2026-12-02 15:31 | 特性 | [SDK · feat: 无障碍观察压缩与diff优化](../../../../features/2026/12/F_20261202_1531_computer-use-788815d0767e.md) |
| 2026-12-02 12:19 | 修复 | [SDK · fix(decisions): retain projected AX names and actionable screenshot text 等 2 项](../../../../bugfix/2026/12/B_20261202_1219_computer-use-641784e19d70.md) |
| 2026-12-02 12:19 | 修复 | [\[macOS\] SDK · fix(macos): preserve clicks on retained standalone cell captions 等 2 项](../../../../bugfix/2026/12/B_20261202_1219_computer-use-5e3e45feee6c.md) |
| 2026-12-02 | 修改 | [PR #53 与 ax-rendering-pipeline 的覆盖核对](../../../../changes/2026/12/C_20261202_doc-pr-53-ax-rendering-parity-20261202.md) |
| 2026-12-01 20:20 | 修复 | [\[macOS\] 公共 !52 · fix(macos): 支持拖动中截图纠偏并修复共享附窗采集](../../../../bugfix/2026/12/B_20261201_2020_public-pr-52.md) |
| 2026-12-01 16:17 | 特性 | [公共 !49 · feat: 完善 Windows、Linux 驱动与 macOS 后台输入基础](../../../../features/2026/12/F_20261201_1617_public-pr-49.md) |
| 2026-12-01 16:17 | 特性 | [SDK · feat: 完善 Windows、Linux 驱动与 macOS 后台输入基础](../../../../features/2026/12/F_20261201_1617_computer-use-45fa55c43984.md) |
| 2026-12-01 15:37 | 修复 | [SDK · feat: 合入无障碍压缩展示并修复观察中的目标与状态失真](../../../../bugfix/2026/12/B_20261201_1537_computer-use-ce4fa61c2286.md) |
| 2026-12-01 00:25 | 特性 | [\[macOS\] SDK · feat: cover native background input and window routing with regressions 等 2 项](../../../../features/2026/12/F_20261201_0025_computer-use-a563b115caed.md) |
| 2026-12-01 00:24 | 特性 | [SDK · feat: improve directed input on Windows and Linux 等 3 项](../../../../features/2026/12/F_20261201_0024_computer-use-51e291e55a46.md) |

[上一级索引](INDEX.md)
