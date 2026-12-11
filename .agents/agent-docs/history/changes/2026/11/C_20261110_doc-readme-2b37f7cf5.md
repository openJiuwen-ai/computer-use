---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-captured-text-reply-20261110/README.zh-CN.md"]
---

# Rust capturedText 回包及 UTF-16 分页准入

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python SDK 源码树为 670551a2f8d2799bdefa641d114563fd3ac493c3，专项基于集成树 d4e92dafffd440b9a891121d19166fb07e176d03。最终专项树为 a512bee5d48dfcd04ac362336b6322f63d92f5fa。Rust 1.85.1 构建的 macOS ARM64 CPython 3.11.16 扩展 SHA-256 为 9bbc89259c038106beb8ae8e85df862aa3505e46e1419c65e52befbab9ce8119。

capturedText 直接在 Connection 由 Rust 准入，Python 解码入口和独立页面入口使用相同 Rust 实现。外层先校验固定字段、未知字段和有序错误，再读取内层页面。页面保留字典或映射代理的键集、浅复制、原有字段顺序和对象身份。UTF-16 分页保留积分型浮点数、数字上限、双单位字符、孤立代理项、覆盖终点和续页边界。读取范围、捕获令牌与会话校验仍由原有调用路径负责。独立生成本地页面的 text_page 由相邻路径维护。

原件 `cua-docs:evidence/sdk-rust-captured-text-reply-20261110/README.zh-CN.md`。 内容摘要 `dd4baeda7baab93b`。

[同月目录](INDEX.md)
