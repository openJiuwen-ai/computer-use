---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-runtime-packages/arm64-worker01-qualification/prefs-factory-candidate/README.zh-CN.md"]
---

# D16-041 ARM 私有偏好候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 attempt-002 的精确 ARM Corretto 11.0.33 在 Fiji 初始化时退出。原 kit 强制使用 FileSystemPreferencesFactory，该工厂创建或锁定偏好文件时依赖 chmod、lockFile0 等 JNI。当前 macOS 原包的 libprefs.dylib 只导出 MacOSXPreferencesFile 所需原生符号。预建目录无法补齐这些符号。JDK 默认工厂用 MacOSXPreferences 与 CFPreferences，现有证据无法将其读写限定在本题目录，故没有用真实用户默认偏好尝试。 原失败及释放 · 精确 JDK 源码与导出符号

候选通过 JDK 的 PreferencesFactory 扩展点为这一个进程提供内存偏好。用户和系统各有一棵独立树，普通读写、枚举、删除、sync 和 flush 依赖该进程内存，进程退出后清除。保留原 Fiji/JDK/AppKit 类、ClassLauncher、GUI 入口、进程级出站限制、私有 ImageJ 用户目录及只作用于本题的独占边界。Java 偏好跨进程持久性不属于 D16-041 原题。

原件涉及 宿主资格、仅供后续独占 Worker01。

原件 `cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-runtime-packages/arm64-worker01-qualification/prefs-factory-candidate/README.zh-CN.md`。 内容摘要 `33c9e3dac7a01de1`。

[同月目录](INDEX.md)
