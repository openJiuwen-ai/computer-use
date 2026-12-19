---
topics: ["target-binding"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/native-directory-port/README.md"]
---

# SDK Rust 迁移原生目录请求与回包绑定

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结基线为 Git 源码树 670551a2f8d2799bdefa641d114563fd3ac493c3。本分段候选 4637ad7084ec5ee616d65d39a18658588e4b0add 在已核对的便携节点元数据 96e35f10ac2ee5dd264d8956aafcdcea0e1c52fc 上加入 三个文件。平台驱动、MCP 和参考 Agent 与冻结基线的 Git 路径一致。测试扩展为 macOS arm64 CPython 3.11 debug，见 指纹。

Rust 按原顺序判断目录能力、Windows 标题与根窗口查询条件。宿主检查原操作租约并执行一次异步请求。Rust 回包绑定依次核对类型、会话、应用、平台及选择器，之后核对窗口标题与批量应用的顺序和覆盖。回包及其嵌套对象以原引用交付。已处理异常的链式关系由现有 Python 宿主异常入口恢复。

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/native-directory-port/README.md`。 内容摘要 `8cf614a78b100169`。

[同月目录](INDEX.md)
