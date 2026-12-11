---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-portable-semantics-20261110/comparison-baseline/README.zh-CN.md"]
---

# 普通读取的差分基线记录

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python 基线树为 670551a2f8d2799bdefa641d114563fd3ac493c3。单独迁移记录构建与恢复的候选树为 d8783f157c78a70b57d5e51d0c240bd8b02067a7。同时集成 Rust 签名处理的候选树为 e3fb7c019fe3f83d1fbe5207e94dfdf4d15f8d8a。两份扩展的 SHA256 与测试日志均附在此目录。

Rust 负责遍历显示树、使用弱引用缓存保存脱离原快照的比较记录，以及生成和恢复溢写数据。普通记录沿用 Python 数据类序列化和关键字绑定语义，原生记录继续通过其句柄溢写和恢复。两个新回归验证原字段与元组顺序、历史 JSON 的嵌套列表、任意 Mapping 关键字输入及重复关键字错误。原生溢写的白盒保护改为观察冻结基线和新版本都使用的普通恢复入口。

原件 `cua-docs:evidence/sdk-rust-portable-semantics-20261110/comparison-baseline/README.zh-CN.md`。 内容摘要 `800422f3fb7e761e`。

[同月目录](INDEX.md)
