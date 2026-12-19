---
topics: ["input-routing"]
sources: ["cua-docs:ga-implementation-input-authorization.zh-CN.md"]
---

# GA 实施记录：全局输入授权与路线隔离

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

旧代码把 exclusive 当作唯一有效桌面模式，并默认赋予完整输入能力。这个常量同时进入 SDK、握手、截图、原生目标检查和客户端配置，无法表达已确认的“第二档允许激活，第三档默认未授权”。仅把模式改名或删除判断会让全局输入继续默认可用。

本轮保留统一执行主干、后台／前台准备、目标范围与模态检查、原生派发终检、有限恢复 Gate、原渠道成对释放和实际输入诊断。只替换过时授权语义及其调用衔接，没有重新建立另一套执行器。

## 机制与选择

日期：2026-11-02。源码基线 98bc48df9a41bff1083ca6099ef8e02f0493c393，证据来自该基线上的当前工作树；不是已发布版本。本记录覆盖阶段 0–1 涉及的授权增量，不表示 GA 完成。

## 验证及边界

没有由本子任务执行真实 UI／HID 操作；真实操作链由主实施任务单独验收。

全部 Python 单元测试在当时工作树通过：938 passed，64 subtests passed，8 项第三方依赖弃用警告。命令使用 NO_PROXY=[网络地址],localhost／no_proxy，仅为测试模型的本地 HTTP 端点绕过代理。日志：python-full.log。

原件 `cua-docs:ga-implementation-input-authorization.zh-CN.md`。 内容摘要 `e0f786e32bacfbac`。

[同月目录](INDEX.md)
