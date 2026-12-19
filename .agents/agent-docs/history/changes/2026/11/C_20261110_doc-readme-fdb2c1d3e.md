---
topics: ["verification"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/linux-arm64-cp311-desktop/README.md"]
---

# [Linux] Linux ARM64 桌面链：恢复夹具与验收记录

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

在 Mac 上用 QEMU Hypervisor.framework 启动独立的 Debian 来宾。没有网卡、宿主磁盘挂载或显示窗口。Xvfb、Openbox、D-Bus、AT-SPI Registry 及 GTK3 测试窗口在来宾里运行。窗口只包含一个改写自有标签并递增回调计数的按钮。两个安装臂均从离线 wheel 安装 SDK、MCP 1.30.0 和驱动；两臂内的 Linux 驱动 wheel 字节相同，所含 129 个驱动源文件与冻结源码逐字节一致。 构建证明

基线源码 670551a2f8d2799bdefa641d114563fd3ac493c3，候选源码 9acba74fd6a1749f3ad00c80c50de8caca23cfbd。扩展、内核、离线依赖和构建输入见各臂的 inputs.json。

原件涉及 实际桌面读写通过的配置。

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/linux-arm64-cp311-desktop/README.md`。 内容摘要 `826a6c5fc84c673f`。

[同月目录](INDEX.md)
