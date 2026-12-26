---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/legacy-cleanup-and-validation.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# v6 旧版遗留清理与集成验收

设计或调查。日期 2026-10-20 采用来源标明的日期。

日期：2026-10-20。基于 main 的 447e52b7，处理 v6 API 已更新但消费方、文档和传输仍保留旧约定的问题。本次不修改三端系统驱动源码，不改变现有原生准备、派发、后台优先与不重放规则。

Decision 首次读取传字典、同步创建 Element · 使用现行关键字参数、异步定位和固定 Element；整批先校验再绑定，输入前的绑定失败不能派发前面的动作

## 机制与选择

可选宿主要求字符串 App 编号 · 目录、任务 schema、程序工作区及恢复结果接受当前整数实例编号，正确保留编号 0；窗口引用经明确转换后选择成员 Window

## 验证及边界

完整 Python 回归：1908 项，1829 项通过、79 项按环境条件跳过；日志 .artifacts/v6-legacy-cleanup/all-tests-verified.log。其中两个构建依赖用例在独立 setuptools 环境另行执行并全部通过。

当前消费方检查在最后一次脚本整理后再次执行：2 项通过；源码、测试和当前／历史探针全部通过 Python 语法检查。

原件 `cua-programmatic-toolkit:docs/proposals/v6/legacy-cleanup-and-validation.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `9317d81659179d7b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/proposals/v6/legacy-cleanup-and-validation.zh-CN.md)

[同月目录](INDEX.md)
