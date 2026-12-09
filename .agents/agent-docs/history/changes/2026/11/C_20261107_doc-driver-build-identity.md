---
topics: ["target-binding", "build-runtime"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/driver-build-identity.md"]
---

# [macOS] macOS driver 构建身份核对（2026-11-07）

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

结论：B0 和 candidate 是两份不同的构建产物，完整 SHA256 不同；但原生源码内容、记录中的构建设置，以及机器码/数据 section 均一致。差异可定位为构建根路径写入符号字符串表，连带符号索引、对齐、UUID 和 ad-hoc 签名变化。不能称二进制完全相同。

SHA256 · b3dfd37a190ff2a3846d6f16e4740cb052b5de881005c741adad4d6c7e0ad87e · 60176a1bba94bf710d7013d44666c33ef06438e928c751b2388d5183aa0109cd

## 验证及边界

本次只做静态只读检查，没有启动、修改、重建或重新签名驱动。REA 仅用于识别两份 Mach-O arm64 产物和 SHA，随后立即关闭；未返回 Evidence ID。详细字段、section hash 和原始 codesign display 见 driver-build-identity.json，可用 driver-build-identity.py 重做比较。

没有历史完整 toolchain/SDK/environment 的不可变快照，不能证明所有历史环境字节相同。现有证据支持“原生输入内容和生成代码一致”，不支持“二进制相同”，也不单凭静态一致性推导运行时延迟完全相同。

原件涉及 输入和代码内容、SHA 差异的解释、证据范围。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/driver-build-identity.md`。 内容摘要 `5c679e9dcc4000ca`。

[同月目录](INDEX.md)
