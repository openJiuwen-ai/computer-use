# 测试、任务验证与夹具 · 2026-12 · 第 3 页 · 2026-12-01 至 2026-12-07

| 日期 | 类型 | 档案 |
| --- | --- | --- |
| 2026-12-07 | 问题 | [\[macOS\] D12-015-render-file-preview · REAPER 的「3 files」预览按钮收到 AXPress 已派发回执，随后的树和窗口目录只读到第一个输出文件。渲染命令一次完成三个文件，独立验收均正确。预览菜单的实际呈现和可观察性仍需对照。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-015-render-file-preview.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-011-render-truncated-and-evidence-write-failed · 候选版的原任务复测先完成三份录音和工程保存，首次导出受磁盘空间不足影响，实际只能读到 6.037 秒。保留截断文件和三份录音，释放测试缓存后从未修改的工程仅重新导出，验收通过。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-011-render-truncated-and-evidence-write-f.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-011-low-storage-during-record · 低磁盘空间提示拉长了两次录制。合成使用三份录音各自的前 10 秒，拼接处和导出音频通过独立校验。测试实例只用工程音轨回送，音频输入通道为零。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-011-low-storage-during-record.md) |
| 2026-12-07 | 问题 | [\[macOS\] D06-058-localized-pages-window-discovery · Pages 测试器原先只按英文应用名查找文档，在这台 Mac 上未定位中文名「Pages文稿」的窗口。补上本地名称并绑定本次唯一文档后，后台三次操作导出两页 PDF，源文档保持打开且文件摘要一致。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d06-058-localized-pages-window-discovery.md) |
| 2026-12-07 | 问题 | [\[macOS\] D04-011-closed-modal-revalidation · 长会话在文件面板关闭后，主窗口上的本地日历菜单点击被旧模态引用挡住，回执确认零派发。单独复现打开并关闭导出面板时，主窗口相同位置可以定向打开菜单。原长链的触发条件待缩小。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d04-011-closed-modal-revalidation.md) |
| 2026-12-07 | 问题 | [\[macOS\] D03-026-offline-reading-list-precondition · 独立 Firefox ESR 测试配置已打开自有页面。实际读到书签和 Save to Pocket 入口，未找到任务所需的离线 Reading List。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d03-026-offline-reading-list-precondition.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-004-dependent-toggle-observation · 一次元素点击同时启用增强对比度与降低透明度。独立运行的窗口收到实时通知并出现视觉变化。后者的 AX 开关呈选中且不可直接编辑，验收脚本已识别此状态，运行结果和复原均独立读回。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-004-dependent-toggle-observation.md) |
| 2026-12-07 | 问题 | [\[macOS\] macOS Finder 的按名称查找在两次任务中无法建立唯一元素。D02-008 重新从当前观察取元素编号后通过，D02-007 通过另一轮导航验收。Finder 选区](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-full-jogqdn-finding-3.md) |
| 2026-12-07 | 修改 | [Compile 在真实文档和跨应用任务中的验证](../../../../changes/2026/12/C_20261207_doc-compile-general-desktop-validation-20261207.md) |
| 2026-12-07 | 修改 | [macOS 随机百题验收](../../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) |
| 2026-12-07 | 修改 | [Computer Use 全量任务运行记录](../../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-full-jogqdn.md) |
| 2026-12-04 17:57 | 特性 | [SDK · feat: 补齐全量回归](../../../../features/2026/12/F_20261204_1757_computer-use-3a7f44cddafd.md) |
| 2026-12-04 17:57 | 修改 | [公共 !67 · feat: 补齐全量回归](../../../../changes/2026/12/C_20261204_1757_public-pr-67.md) |
| 2026-12-04 13:07 | 特性 | [\[macOS\] SDK · feat(sdk): 接入独立 macOS 登录会话的 AgentComputer 等 2 项](../../../../features/2026/12/F_20261204_1307_computer-use-6e1af77053c5.md) |
| 2026-12-03 20:40 | 修复 | [SDK · feat: 按当前 SDK 契约修复全仓回归](../../../../bugfix/2026/12/B_20261203_2040_computer-use-9d9f4109c9fe.md) |
| 2026-12-03 18:56 | 特性 | [\[macOS\] SDK · feat: 补齐 macOS 后台输入与接收者的原生全量回归](../../../../features/2026/12/F_20261203_1856_computer-use-a3c237f7d4dd.md) |
| 2026-12-03 18:53 | 修改 | [公共 !68 · feat: 提交后台执行的真机验收脚本与结果判定回归](../../../../changes/2026/12/C_20261203_1853_public-pr-68.md) |
| 2026-12-03 18:51 | 特性 | [SDK · feat: 区分后台执行的核心 UT 与跨平台全量回归 等 6 项](../../../../features/2026/12/F_20261203_1851_computer-use-273a341b24ee.md) |
| 2026-12-03 17:56 | 修改 | [公共 !66 · feat: 补齐无障碍观察、元素绑定与显示压缩的全量回归](../../../../changes/2026/12/C_20261203_1756_public-pr-66.md) |
| 2026-12-03 17:49 | 特性 | [SDK · feat: 保留公共分支已有的列包含关系回归 等 2 项](../../../../features/2026/12/F_20261203_1749_computer-use-b7567ba9c658.md) |
| 2026-12-03 17:49 | 特性 | [SDK · feat: 恢复无障碍引用、几何布局与差分的全量回归 等 2 项](../../../../features/2026/12/F_20261203_1749_computer-use-71c0a842ddd9.md) |
| 2026-12-03 17:48 | 修改 | [\[macOS\] 公共 !65 · feat: 补齐 macOS 后台输入和窗口接收者的原生回归](../../../../changes/2026/12/C_20261203_1748_public-pr-65.md) |
| 2026-12-03 16:25 | 修改 | [公共 !62 · \[mirror\] openJiuwen-ai/computer-use#79: docs(osworld): add the agent's skills, tests and reproduction guide (3/3)](../../../../changes/2026/12/C_20261203_1625_public-pr-62.md) |
| 2026-12-02 17:54 | 修改 | [SDK · merge: sync Decisions with public drag and sharing regressions](../../../../changes/2026/12/C_20261202_1754_computer-use-7f36b9d0edd2.md) |
| 2026-12-02 17:53 | 修改 | [公共 !54 · 补充分段拖动与共享附窗采集回归覆盖](../../../../changes/2026/12/C_20261202_1753_public-pr-54.md) |
| 2026-12-02 17:53 | 修改 | [SDK · 补充分段拖动与共享附窗采集回归覆盖](../../../../changes/2026/12/C_20261202_1753_computer-use-187fdebedc2c.md) |
| 2026-12-02 | 设计 | [\[macOS\] OS-Omni macOS 实机验证与缺陷复盘](../../../../designs/2026/12/D-20261202-doc-os-omni-breadth-20261202.md) |
| 2026-12-02 | 设计 | [Decisions 对齐公共 develop 与 PR #53 的实机验收](../../../../designs/2026/12/D-20261202-doc-decisions-pr53-integration-20261202.md) |
| 2026-12-02 | 设计 | [\[macOS\] Decisions 在四个真实 macOS 应用中的验收](../../../../designs/2026/12/D-20261202-doc-decisions-osomni-20261202.md) |
| 2026-12-01 11:34 | 修改 | [SDK · Local verification of SDK and driver foundations](../../../../changes/2026/12/C_20261201_1134_computer-use-0fe44e8a88df.md) |
| 2026-12-01 00:25 | 特性 | [\[macOS\] SDK · feat: cover native background input and window routing with regressions 等 2 项](../../../../features/2026/12/F_20261201_0025_computer-use-a563b115caed.md) |
| 2026-12-01 00:15 | 特性 | [SDK · feat: cover native background input and window routing with regressions 等 2 项](../../../../features/2026/12/F_20261201_0015_computer-use-c75ec244bb48.md) |

[上一级索引](INDEX.md)
