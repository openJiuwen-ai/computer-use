---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/codex-full-parity-20261024.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# Full 观察与 Codex 对照：压缩、信息保全与剩余差距

研发或验收记录。日期 2026-10-24 采用来源标明的日期。

这轮已完成以下三个机制的修复，并用同一份原始事实分别计量：

原生字段仅保存在内部。 某些具备名称或值的控件没有在正文展示独有 identifier，访达被折叠标签上的 ID 也属于这一类。现在可见节点显示完整 ID，折叠来源使用带精确来源编号的公开声明；相同 ID 不合并对象身份，长 ID 不截断。补齐这些字段使计算器增加 117 token、访达增加 109、腾讯会议增加 177、文本编辑增加 63，其余四项各增加 7。10 项 ID 机制测试通过，包含编号与 diff 保留；证据见 identifier-preservation/。

## 机制与选择

offline-audit/frozen-04/ 对第 2 节八份事实统一回放，开始与结束的 SDK 源码哈希一致。这是当前格式化代码与原采集头部 recipe 的完整结果，不是一次新鲜 API 采样。

应用 · 项目回放完整 token · Codex 原采样完整 token · 项目／Codex

## 验证及边界

当前已安装组件的静态复核仍确认了独立变换顺序：标签关联、向可选择祖先组织内容、非描述子树清理、空且禁用节点清理、单元素组简化、冗余层级压缩、重复静态文字处理、链接组织、相邻文字组织。

组件：Codex Computer Use 26.1015.1001540，@oai/sky 0.7.12、@oai/cua 0.2.6。原生服务 SHA-256：ef4f4dc20e64ee29027bf178f553c0c39b9cfa517a4cd39734510259f23c058a。完整证据及推断范围见 rea/findings.zh-CN.md；既有公开研究见Codex full 逆向记录。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/codex-full-parity-20261024.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `764be8fc148f6561`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/archive/acceptance/2026-10/read/codex-full-parity-20261024.zh-CN.md)

[同月目录](INDEX.md)
