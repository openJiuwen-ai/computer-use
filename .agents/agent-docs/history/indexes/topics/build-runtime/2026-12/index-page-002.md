# 构建、权限、发布与驱动生命周期 · 2026-12 · 第 2 页 · 2026-12-01 至 2026-12-08

| 日期 | 类型 | 档案 |
| --- | --- | --- |
| 2026-12-08 | 修改 | [Build Computer Use from source](../../../../changes/2026/12/C_20261208_doc-build-from-source-en.md) |
| 2026-12-08 | 修改 | [从源码构建 Computer Use](../../../../changes/2026/12/C_20261208_doc-build-from-source.md) |
| 2026-12-08 | 修改 | [\[macOS\] 在 macOS 上从源码构建 Computer Use](../../../../changes/2026/12/C_20261208_doc-4089bfcd5.md) |
| 2026-12-08 | 修改 | [\[Windows\] 在 Windows 上从源码构建 Computer Use](../../../../changes/2026/12/C_20261208_doc-08931e77f.md) |
| 2026-12-08 | 修改 | [\[Linux\] 在 Linux 上从源码构建 Computer Use](../../../../changes/2026/12/C_20261208_doc.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · 原生窗口已有可用画面时，纯截图串行等待无响应的可选 AX 目录查询](../../../../bugfix/2026/12/B_20261208_cua-0497-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · 后台窗口层序恢复未确认时，已派发操作使 SDK 会话失效](../../../../bugfix/2026/12/B_20261208_cua-0494-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Fiji 另一启动模式下窗口截图超时](../../../../bugfix/2026/12/B_20261208_cua-0450-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Blender 定向点击多次重复采样原生窗口边界](../../../../bugfix/2026/12/B_20261208_cua-0403-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Chrome 主树授权按钮被绑定到父窗口而非确认的权限弹窗](../../../../bugfix/2026/12/B_20261208_cua-0385-repair.md) |
| 2026-12-08 | 修复 | [\[macOS\] 修复 · Chrome 权限弹窗元素误用自身窗口采样父文档证据](../../../../bugfix/2026/12/B_20261208_cua-0384-repair.md) |
| 2026-12-07 23:36 | 问题 | [\[macOS\] 宿主磁盘不足中断 Blender 与 REAPER 产物写入和证据留存](../../../../issues/2026/12/I_20261207_2336_cua-0400-d12-038-insufficient-workspace-storage.md) |
| 2026-12-07 23:34 | 问题 | [\[macOS\] Blender 启动夹具传入不受支持的 --noaudio](../../../../issues/2026/12/I_20261207_2334_cua-0399-d12-038-runner-invalid-noaudio-flag.md) |
| 2026-12-07 23:17 | 问题 | [\[macOS\] OpenSCAD、FreeCAD、QGIS 与 ParaView 打开文件或选项模态后 AX 回报效果未知](../../../../issues/2026/12/I_20261207_2317_cua-0398-d15-043-save-ax-modal-timeout.md) |
| 2026-12-07 21:08 | 问题 | [\[macOS\] Chrome 主树授权按钮被绑定到父窗口而非确认的权限弹窗](../../../../issues/2026/12/I_20261207_2108_cua-0385-d01-054-parent-publication.md) |
| 2026-12-07 21:00 | 问题 | [\[macOS\] Chrome 权限弹窗元素误用自身窗口采样父文档证据](../../../../issues/2026/12/I_20261207_2100_cua-0384-d01-054-document-witness.md) |
| 2026-12-07 | 问题 | [\[macOS\] D16-044-ax-and-window-capture-unavailable · Fiji 已打开由 ImageJ 独立确认的 256×256×40、16 位校准体数据。菜单拒绝后独立 AX 也读不到窗口和菜单栏，另一启动模式的 SDK 截图超时。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d16-044-ax-and-window-capture-unavailable.md) |
| 2026-12-07 | 问题 | [\[macOS\] D16-044-3d-launch-accessibility-lock · Fiji 3D Viewer 从普通界面启动时，Java3D 渲染器持有 AWTTreeLock 并等待 AppKit，同时 Java 无障碍线程等待同一把锁。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d16-044-3d-launch-accessibility-lock.md) |
| 2026-12-07 | 问题 | [\[macOS\] D15-005-freecad-path-package-dependency · FreeCAD 0.21.2 可打开工程图。Path 工作台导入其随包 NumPy 时，动态加载器因 libgfortran 的重复 LC_RPATH 拒绝加载，未能建立型腔刀路用例的初态。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d15-005-freecad-path-package-dependency.md) |
| 2026-12-07 | 问题 | [\[macOS\] D13-024-idea-first-run-agreement · IntelliJ IDEA 2023.3.8 的官方包和 JDK 17 已验证，Java 测试夹具编译成功。新配置启动时显示使用协议，调试任务停在环境准备，未执行调试操作。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d13-024-idea-first-run-agreement.md) |
| 2026-12-07 | 问题 | [\[macOS\] D12-026-kdenlive-runtime-crashes-before-task · Kdenlive 24.12.3 在 MLT 启动时因重复注册 opencv-caffe.proto 退出。24.08.3 能打开并设置 640×360、25 fps。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d12-026-kdenlive-runtime-crashes-before-task.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-089-voiceover-welcome-effect · 首次启用旁白先出现欢迎窗。点击「使用旁白」返回 AX 无法完成和效果未知。等待并核验旁白进程启动后，原调用的效果得到确认，转子随后依次到达 Results 和 Notes。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-089-voiceover-welcome-effect.md) |
| 2026-12-07 | 问题 | [\[macOS\] D01-054-document-witness · 权限浮层控件的 AXWindow 属于另一原生窗口。现有修复会从原窗口采样继承的文档证据，并保留可证实的同窗口代理更新。](../../../../issues/2026/12/I_20261207_dataset-2026-12-07-random-100-d01-054-document-witness.md) |
| 2026-12-04 | 修改 | [MCP: build, install and integrate from source](../../../../changes/2026/12/C_20261204_doc-mcp-en.md) |
| 2026-12-04 | 修改 | [MCP：从源码构建、安装与接入](../../../../changes/2026/12/C_20261204_doc-mcp.md) |
| 2026-12-04 | 修改 | [Compile 生成包的接口与复用效果](../../../../changes/2026/12/C_20261204_doc-compile-package-interfaces-and-reuse-20261204.md) |
| 2026-12-03 16:34 | 修改 | [SDK · Codex worktree snapshot: startup-cleanup](../../../../changes/2026/12/C_20261203_1634_computer-use-29d782384d42.md) |
| 2026-12-03 10:56 | 特性 | [\[macOS\] SDK · feat: 为并行的 macOS 父进程驱动分配独立启动路径](../../../../features/2026/12/F_20261203_1056_computer-use-62f15e9928f4.md) |
| 2026-12-02 17:51 | 修复 | [SDK · fix(compile): keep generated experience packages out of Git](../../../../bugfix/2026/12/B_20261202_1751_computer-use-d2177a922cc7.md) |
| 2026-12-02 | 修改 | [版本标签 v0.1.1-alpha.1](../../../../changes/2026/12/C_20261202_release-v0-1-1-alpha-1.md) |
| 2026-12-01 00:24 | 特性 | [\[macOS\] SDK · feat: package the macOS input driver and its signing requirements](../../../../features/2026/12/F_20261201_0024_computer-use-d3f06798ca16.md) |
| 2026-12-01 00:15 | 特性 | [\[macOS\] SDK · feat: package the macOS input driver and its signing requirements 等 2 项](../../../../features/2026/12/F_20261201_0015_computer-use-e7bb1aa09a52.md) |
| 2026-12-01 | 修改 | [开发打包](../../../../changes/2026/12/C_20261201_doc-packaging.md) |
| 2026-12-01 | 修改 | [MCP: build, install and integrate from source](../../../../changes/2026/12/C_20261201_doc-mcp-en.md) |
| 2026-12-01 | 修改 | [MCP：从源码构建、安装与接入](../../../../changes/2026/12/C_20261201_doc-mcp.md) |
| 2026-12-01 | 修改 | [DeepAgent: build, install and integrate from source](../../../../changes/2026/12/C_20261201_doc-deepagent-en.md) |
| 2026-12-01 | 修改 | [DeepAgent：从源码构建、安装与接入](../../../../changes/2026/12/C_20261201_doc-deepagent.md) |
| 2026-12-01 | 修改 | [Build Computer Use from source](../../../../changes/2026/12/C_20261201_doc-build-from-source-en.md) |
| 2026-12-01 | 修改 | [从源码构建 Computer Use](../../../../changes/2026/12/C_20261201_doc-build-from-source.md) |

[上一级索引](INDEX.md)
