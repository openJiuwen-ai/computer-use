---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-exact-runtime-options.zh-CN.md"]
---

# D16-041 Fiji 指定版本恢复选项

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

冻结要求为 Fiji 2.14.0、ImageJ1 1.54f、Java 11。两台现有安装的文件读回为 Fiji 2.18.0、ImageJ1 1.54p、Zulu Java 21.0.7。App bundle 的 2.0.2 是外层启动器信息。历史 D16-041 的测试 TIFF 和实际阈值操作仍有证据，但旧执行报告没有独立确认要求的版本组合。相邻 D16-042 明确记录 Fiji 2.18.0 / ImageJ1 1.54p。检查历史初态树、测试 VM 应用清单和工作区文件名后，未发现一份可直接恢复的本地 2.14.0 / 1.54f / Java 11 成品。 本轮版本取证 · 正式前置条件 · 历史相邻任务版本

Fiji 2.14.0 历史 macOS 包 · ImageJ 官方 2023-07-10 release 目录列 fiji-2.14.0-macosx.zip，约 452 MB。发布 tag 122136e 的 POM 继承 pom-scijava 36.0.0，并依赖 net.imagej:ij；该父 POM 明确钉到 1.54f。 · 目录没有标注 arm64 或内置 JRE 版本。发布依赖钉版本不能代替 ZIP 中实际 JAR manifest、launcher Mach-O 和 JRE 检查。若 launcher 是 Intel，须先验证客体支持该兼容运行方式和匹配架构的 Java 11，再单列其执行形态。

原件涉及 后续宿主归档核验。

原件 `cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-exact-runtime-options.zh-CN.md`。 内容摘要 `6cba127defedae84`。

[同月目录](INDEX.md)
