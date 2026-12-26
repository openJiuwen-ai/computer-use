# 从源码构建 Computer Use

[返回 README](../README_CN.md) | [English](build-from-source.en.md)

选择目标系统。每份指南都包含工具链和系统依赖、wheel 构建与安装、桌面验证及常见故障。

| 系统 | 源码构建指南 |
| --- | --- |
| macOS 14 或以上版本，Apple 芯片或 Intel | [在 macOS 上构建](build-from-source/macos.md) |
| Windows 10 1903 或以上版本，或 Windows 11，x64 | [在 Windows 上构建](build-from-source/windows.md) |
| glibc Linux，x86_64 或 ARM64 | [在 Linux 上构建](build-from-source/linux.md) |

正式发版、独立驱动制品和跨平台组包见[发布组包](../PACKAGING.md)。

## 本地开发

在源码目录迭代时，按对应平台的步骤进行 editable 安装、重建和更新。

- [macOS 本地开发](build-from-source/macos.md#本地开发)
- [Windows 本地开发](build-from-source/windows.md#本地开发)
- [Linux 本地开发](build-from-source/linux.md#本地开发)

## 可选的 openJiuwen CUA 悬浮窗

[启动与平台范围](../README_CN.md#openjiuwen-cua-悬浮窗)。wheel 包含前端源码、npm 锁文件和 macOS 适配器源码。首次从目标系统运行 `openjiuwen-cua` 时，使用本机 Node.js 22.12+ 和 npm 安装与系统架构匹配的 Electron 并编译 TypeScript，随后从用户缓存启动。macOS 还需要 Xcode 命令行工具。开发版添加 `--dev`。直接使用命令行或 SDK 不需要准备前端。
