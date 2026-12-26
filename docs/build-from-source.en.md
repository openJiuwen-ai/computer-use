# Build Computer Use from source

[Back to README](../README.md) | [简体中文](build-from-source.md)

Choose your target platform. Each guide covers toolchain and system dependencies, wheel builds and installation, desktop verification, and troubleshooting.

| Platform | Source build guide |
| --- | --- |
| macOS 14 or later, Apple silicon or Intel | [Build on macOS](build-from-source/macos.en.md) |
| Windows 10 version 1903 or later, or Windows 11, x64 | [Build on Windows](build-from-source/windows.en.md) |
| glibc Linux, x86_64 or ARM64 | [Build on Linux](build-from-source/linux.en.md) |

For official releases, separate driver artifacts, and cross-platform wheel assembly, see [release packaging](../PACKAGING.md).

## Local development

Follow the platform guide for editable installation, rebuilds, and updates.

- [Local development on macOS](build-from-source/macos.en.md#local-development)
- [Local development on Windows](build-from-source/windows.en.md#local-development)
- [Local development on Linux](build-from-source/linux.en.md#local-development)

## Optional openJiuwen CUA floating panel

See [launch commands and platform support](../README.md#openjiuwen-cua-floating-panel). The wheel includes the TypeScript sources, npm lockfile and macOS adapter sources. The first `openjiuwen-cua` launch uses Node.js 22.12+ and npm to install the local Electron runtime and build the UI in the user cache. macOS also requires Xcode command line tools. Add `--dev` for the developer view. The CLI and SDK run independently of the front end.
