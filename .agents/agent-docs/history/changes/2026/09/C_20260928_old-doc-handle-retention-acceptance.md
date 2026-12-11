---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/handle-retention-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 持续会话中的对象与截图回收验收

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-28。修复 SDK 对已放弃 App、窗口及截图的永久保留；没有增加模型方法或改变输入路线。

## 机制与选择

Computer、Controller 的实例复用缓存原来使用强引用 Map。ObservationStore 的全局窗口表又保存整个 View，其中包含 PNG 和图像来源关联。因此，即使模型不再持有某个窗口，Computer 仍能间接保留其截图，直到整个会话结束。

现在按对象的实际使用期限管理状态：

## 验证及边界

桌面脚本只创建、操作和关闭自己的原生夹具，记录实际事件、所有命令、观察、截图及桌面采样。需要正常无障碍／录屏权限。类型与文档示例检查、366 项当前工作区主测试均通过；工作区另有用户修改，不能据此声称它们全部属于本修复。

提交 39f1f68 后从 Git 纯归档独立安装，使用 Node 22.18 运行 README 的 npm run setup，Swift 构建成功；随后 366 项主测试、101 项 Agent 测试和类型／文档示例检查全部通过。虚拟机实际部署的 95 个核心源文件、Skill 与提交哈希一致，本机执行的 Agent 模块也一致。初次归档脚本因旧 Python 不支持 extractall(filter=...) 未完成，随后使用系统 tar 正确解包并重新执行；只将后一次独立目录的日志计为安装证据。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/handle-retention-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `fee1ac45bd7eea7d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/handle-retention-acceptance.zh-CN.md)

[同月目录](INDEX.md)
