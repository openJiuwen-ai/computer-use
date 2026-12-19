---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-049-native-numeric-ax/marker-probe.zh-CN.md"]
---

# Firefox 原 HTTP 端口的只读 marker 对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

已准备独立诊断 read_firefox_port_markers.swift。它限定为现有 Worker02 私有 profile 和准确的 Firefox PID、进程启动时间、当前前台、CG 窗口、局部焦点及 DOM 标识 networkProxyHTTP_Port，草稿值必须仍为数值 12。诊断不会启动应用、改变焦点、写 AX 属性或发送输入。它只做被动权限检查。若签名诊断执行环境已有 AX 权限不足，停止并保留回执。 诊断源码

本地已编译并通过严格 ad-hoc 验签，暂未在桌面运行。构建机临时二进制 [本机路径] SHA256 3406ef344988637c0f5b7b16f929f10af99e24991f0f9ac40d9755b495796776，源码 SHA256 70f5613572d973a2cb86817f1138b2c1203008ce687a7bb9c0d057f173cb7f71。仅供未来单独授权的隔离验证。也可用 swiftc -O 从源码重新编译，再按诊断标识 local.computer-use.diagnostic.firefox-port-markers 严格验签。

原件涉及 探针读什么、未来桌面操作。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-049-native-numeric-ax/marker-probe.zh-CN.md`。 内容摘要 `48f938a1e612fc50`。

[同月目录](INDEX.md)
