---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/implementation-and-validation.zh-CN.md@ed911c3e4b7b", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 Python API：实施与验收

设计或调查。日期 2026-10-20 采用来源标明的日期。

日期：2026-10-20。公共接口已按 v6 设计落入当前工作目录；现行 API、SDK 声明、平台 Skill 和示例同步。包版本仍为 0.0.1，原生线协议仍为 version 5；API 设计版本与发布版本分别管理。

只修改公共 Python 及必要的调用适配、文档和测试，没有修改 macOS／Windows／Linux 的驱动实现或原生执行协议。既有原生准备、后台优先、前台辅助授权、模态与身份检查、派发 Gate、清理和不重放规则继续复用。独立的引用复用调查没有被宣称全部解决。

## 验证及边界

公共 SDK 经真实 JSONL 子进程测试，覆盖整数与名称分支、签名／关键字参数、读模式、菜单和无窗口应用、固定目标、启动归属接续、分页与跨对象拒绝、图像交付和不重放。另有独立的当前接收者、图像合成／逆映射及公共签名合同测试；Linux／Windows 的既有原生机制与协议测试继续运行。

本轮还补充了“主读取期间弹窗消失”的故障机制回归：丢弃已离开成员目录的旧视图，观察当前已确认成员，不改标旧视图、不向消失窗口发送请求。

原件 `cua-programmatic-toolkit:docs/proposals/v6/implementation-and-validation.zh-CN.md@ed911c3e4b7b`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `f5b6555c4a0cacc7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/v6/implementation-and-validation.zh-CN.md)

[同月目录](INDEX.md)
