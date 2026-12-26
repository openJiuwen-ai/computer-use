---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/status/native-observation-implementation.zh-CN.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# 原生图与协议 6：第一阶段实施记录

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

日期：2026-10-23。源码基点：d001ca62068c1fe591561221188da47ec7d6f922，加本轮工作树修改。

> 本文记录原始图传输统一阶段，保留当时的模型和验收结果。其 Python 公共模型已由统一事实图方案替换；当前类不再是原生包装对象图。以下测试数字仅属于第一阶段。

## 验证及边界

最终完整 Python／可移植测试共 2160 项通过，97 项因平台或环境条件跳过；架构检查、文档链接与 Skill/API 签名检查通过。公共回归包含历史操作、协议、展示、diff、绑定、分页及不重放机制；冻结行为基线未重写。新增原生图机制验证包括共享／循环引用、不可变注册表、原始类型、错误、几何、续读及缓存容量。

当前 macOS 上直接从源码启动独立 SDK 进程，四种实际应用的完整读取通过严格图解码、再编码及语义投影：

原件 `cua-programmatic-toolkit:docs/status/native-observation-implementation.zh-CN.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `3db406bb288930c7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/status/native-observation-implementation.zh-CN.md)

[同月目录](INDEX.md)
