---
topics: ["verification"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/linux-arm64-cp311-desktop-8fda82a3/README.md"]
---

# [Linux] Linux ARM64 CPython 3.11 固定候选 8fda82a3 实机验收

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

候选源码 8fda82a35ca1df56452c3569d38e4e58f721bef2，冻结基线 670551a2f8d2799bdefa641d114563fd3ac493c3。候选 Rust 扩展使用 PyO3 0.30.1，SHA-256 为 273fcf66d288918db4896717a499a4f62975c78e2b1da0473747cd8cfe9a2738。已安装 SDK wheel SHA-256 为 f7dae29896957c095ee5f885f51c48df87a689ae92231b4919134d338769afeb。

在无网卡、无宿主显示窗口的 Debian ARM64 客体安装候选。CPython 3.11.18、glibc 2.36。复用 共享 AT-SPI 总线夹具。直调 SDK 和原样 MCP 分别完成绑定、全树、保留详情、语义点击、两次显式读取。每层 47 条真实请求和四次五节点 linux.atspi 观测，保留详情零原生请求。唯一的写入是 native_action，foreground=false，GTK 控件独立记录一次回调。步骤请求数量、请求方法、查询与派发签名顺序与基线一致。 SDK 实际对照 · MCP 实际对照

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/linux-arm64-cp311-desktop-8fda82a3/README.md`。 内容摘要 `6292456f3bff1362`。

[同月目录](INDEX.md)
