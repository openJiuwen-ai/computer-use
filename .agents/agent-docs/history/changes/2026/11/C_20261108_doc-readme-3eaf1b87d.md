---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-runtime-packages/arm64-java-bootstrap/README.zh-CN.md"]
---

# D16-041 Fiji 2.14.0 的 ARM Java 启动前置核对

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Info.plist 的原入口是 ImageJ-macosx，原 bundle ID 为 org.fiji，启动器仅 x86_64。其静态 Mach-O 默认目标指针实际指向 net.imagej.Main。默认分支把 -ijjarpath jars -ijjarpath plugins 交给 net.imagej.launcher.ClassLauncher，再传原目标。安装根用作 ij.dir、imagej.dir、fiji.dir 和默认 plugins.dir。

imagej-launcher-6.0.2.jar 的 Main-Class 是上述 ClassLauncher。-ijjarpath 从 ij.dir 递归载入 JAR。默认 GUI 目标 net.imagej.Main 和 Fiji JAR 自己的 sc.fiji.Main 都调用 new ImageJ().launch(args)。保留前者可匹配原启动器。版本探针的 patch.ij1=false 仅用于无初始化检查，Fiji 的兼容补丁也读取该属性。

## 机制与选择

用封存 ARM JDK 执行 java -version 得到 11.0.33+10-LTS。下面的独立版本见证通过实际 ClassLauncher 加载精确 Fiji、ImageJ2 和 ImageJ1 类，Class.forName 的 initialize 参数为 false，同时检查实际 CodeSource 与版本。ImageJ1 常量 ij.ImageJ.VERSION 的静态值为 1.54f。没有运行 Fiji 应用 main、启动窗口、注册应用、联网、安装或访问 guest。 实际 CLI 输出 · 见证源码

"$java_home/bin/javac" -d "$witness_classes" FrozenVersionWitness.java

原件 `cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-runtime-packages/arm64-java-bootstrap/README.zh-CN.md`。 内容摘要 `726b47eff1d5b6c6`。

[同月目录](INDEX.md)
