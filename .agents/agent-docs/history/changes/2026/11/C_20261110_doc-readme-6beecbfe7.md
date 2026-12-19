---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-target-resolution-20261110/menu-resolution/README.md"]
---

# 菜单写入解析的 Rust 迁移

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

原始 Python SDK 源码树为 670551a2f8d2799bdefa641d114563fd3ac493c3。候选源码树为 b97b67416f3e4048a35cf747ea8f9beaa4654c98，基于已验收的滚动分段 349fcbde1d874331d1dc231d49af866eab7c03c6。候选运行自 menu-resolution.dsuswbLm/source，使用 macOS arm64 的 CPython 3.11.16。扩展和相关源码的校验值见 candidate-files.sha256。

427 个场景、1,177 条有序事件逐字节一致。对照使用 SDK 实际查询图及替身原生端口，覆盖应用菜单与窗口内菜单的路线门槛、显式祖先约束、反向关系、子项续页、同一层的子菜单数量、已缓存事实、原始绑定重检、作用域和模态拒绝，以及原异常对象与当前任务取消。子菜单读取及重新检查均使用原任务和预算。候选保留菜单阶段的原 Python 端口注入位置，实际祖先、子菜单及重检决策由 Rust 执行。

原件 `cua-docs:evidence/sdk-rust-target-resolution-20261110/menu-resolution/README.md`。 内容摘要 `7c7d3b8c0b32bc85`。

[同月目录](INDEX.md)
