---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/v5/execution-backend-sdd.zh-CN.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# Python API 到原生执行：当前实现 SDD

设计或调查。日期 2026-10-23 采用Git 提交日期。

元素指针已随本节固定源码提交，可以从同一套公开 App.element(...).click() 进入；不需要复制未跟踪文件或安装工作区补丁。其复现算法、参数及真实效果见 12.12.1–12.12.2。默认 Computer() 仍为 v3；宿主选择 nativeComputer() 才使用这里的原生合同。

原 Element 无可用主动作时，可声明 pointer_sequence/click；普通点击仍优先等价对象动作 · 不表示所有几何可见节点都是独立可点控件，也不逐节点试点以生成展示标记

## 机制与选择

> v6 结构更新（2026-10-19）：当前 Python 与三端驱动的内部职责按层次化 Pipeline 重构，公开 API、协议 5 及动作行为沿用。当前目录、读写阶段、数据合同、状态归属与原生边界见Pipeline 实现，完成状态与新一轮证据见v6 实施记录。下文按历史日期记录的旧模块组织与测试数量保留其历史语境；重建时使用同一提交内的当前源码，不恢复已被替代的 ProjectionState 或单体 Engine。

> 旧代码清理更新（2026-10-15）：已删除无生产调用的旧树 DTO、能力推导、窗口概览、元素路径解析、文字替换策略，以及 tests/fixtures/legacy_macos 中的旧驱动副本和相关旧 API 探针；不为旧版本保留运行时兼容。当前模型 API、协议 5 和原生输入路线保持不变。ApplicationElements 只保留当前使用的对象身份、provider、祖先／上下文和不可变文本；历史展示字段与查询回调已移除。

## 验证及边界

真 JSONL 公共 API 增加 10 项启动阶段测试：直接回执与窗口所属实例分开、延迟窗口、启动器退出、失败后同 App 重读、重复候选、部分目录、安装项替换、固定根消失、取消和旧 session。相关 74 项定向测试通过。

冻结全量 1410 项、0 跳过、92.914 秒通过。23 个生产 C# 文件继续以官方 SDK／C# 5／net48 编译；macOS 生产源未变，已有探针按源码／二进制核对复用。没有新增 macOS 或 Windows GUI 证据。

原件 `cua-programmatic-toolkit:docs/archive/designs/v5/execution-backend-sdd.zh-CN.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `60ea9e1ea0e7a19e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/archive/designs/v5/execution-backend-sdd.zh-CN.md)

[同月目录](INDEX.md)
