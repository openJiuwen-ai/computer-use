---
topics: ["project-evolution"]
sources: ["cua-docs:synchronous-model-api-proposal-20261103.zh-CN.md"]
---

# 模型侧同步 API 提案

设计或调查。日期 2026-11-03 采用来源标明的日期。

日期：2026-11-03。状态：用户已明确要求实现，公开同步 SDK 与模型接口已在本轮工作树落地并完成有界验收。 实现位置为 [本机路径]。下文提案部分保留实施前的源码分析及取舍；实施版本与实际证据见末节，不能把实施前的异步接口描述当作当前公开合同。

用户反馈：模型有多次忘记 await，且 element() 本身异步使 app.element(name).click() 这样的自然链式表达不可用。这里讨论消除这一类接口失误，不能把它解释为所有后端可靠性问题都可由同步化解决。

## 机制与选择

同步 API 会阻塞调用线程。直接嵌入已有 asyncio／GUI 程序的开发者应在工作线程／现有 worker 中运行同步操作，宿主继续异步等待整个工作单元。是否额外提供明确的异步开发者入口，应依据真实集成需求决定；当前不为保留旧设计而向模型同时展示两套接口。无论以后有几种调用方式，读写主干和状态权威都保持一份。

实施时先完成一条无 await 的 read → element → replace → 同元素 key → 结果观察，以及直接 element(...).click()；检查方法返回实际对象／回执而非 Future、错误定位正确、固定引用和真实交付不变。随后覆盖取消／超时与已派发不重放、会话关闭及必要的原有窗口／图像链。验收不只检查“没有 coroutine warning”，而是明确动作真实执行，且没有新并发、重复输入或输出归属退化。

## 验证及边界

公开 Computer、UI、App、Window、Element 操作与 Observation.read_details() 现为同步方法。element() 完成解析后返回固定 Element，可直接链式操作；没有公开的旧异步方法、AsyncComputer 或同时兼容 await 的返回对象。新增 Computer.close() 与 with Computer() 用于确定地关闭会话。

SessionExecutor将整个公共操作提交给持续运行的事件循环；原 Pipeline、原生派发及清理仍走同一主干。独立 SDK 持有私有循环线程；MCP 使用 Runtime 所属循环，普通模型脚本在线程中执行。Controller／目标绑定、输出与实际图像交付回调仍回到所属执行域，查询、等待与动作不会逐 Pass 跨线程重新分配任务。

原件 `cua-docs:synchronous-model-api-proposal-20261103.zh-CN.md`。 内容摘要 `f6d897bc9ad260cc`。

[同月目录](INDEX.md)
