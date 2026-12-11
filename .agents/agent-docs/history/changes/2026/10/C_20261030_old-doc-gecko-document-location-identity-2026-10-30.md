---
topics: ["target-binding", "documentation"]
sources: ["cua-programmatic-toolkit:docs/research/control/gecko-document-location-identity-2026-10-30.zh-CN.md", "document-revision:94661399fafa18fa06dbc6a3066249d29a3a121b"]
---

# Gecko 原文档位置与元素身份

研发或验收记录。日期 2026-10-30 采用来源文件或批次日期。

开发案例 VMRUN-INPUT-01 中，Firefox 设置搜索框一次替换“代理”只派发了“代”。原字段后续校验在保留的 AXWebArea context 上拒绝；前后 URL 为 about:preferences%23privacy / %23searchResults。原 journal 没有记录具体 changedKeys，因此 URL 是源调用与前后事实支持的归因，不能把新的公开编号当原生对象重建的证明。

独立只读对照确认，安装的 Firefox159.0/BuildID20261022150525 在一次分类切换后，同一保留 Doc 的 URL 改变、实际原窗口父链仍成立；真导航及相同 URL reload 后，旧 Doc 直接返回 invalidUIElement。END marker 不是文档 epoch，AX IPC 也不能可靠保留字面 # 与原始 %23 的区别。本机制不使用 marker 或百分号解码。

## 验证及边界

普通 URL 匹配路径不增加 AX 查询。四条 Parent 边的组合夹具在冲突时新增4次 Parent、2次中间 Role及3次终点 live getter；资格/进程核对与 timeout 配置属于明确的资源/query步骤。非原位置的长文本可能消耗原30秒预算；不能缓存跨 scalar 授权或延长期限以规避这一成本。

生产回归经过真实 Inspection、registry、replacement owner、receiver readiness 与 PairedInput：原策略在第一 scalar 后 partial/stale，候选同一次组合发送完整文本。矩阵覆盖新 Doc/相同 URL reload、原字段移父、原 Doc仍可读但原链断、同 Doc合法移动、unknown/invalid、模式/模态/取消、check/refine一致与新字段首次位置。

原件涉及 合同与所有者、范围与验证、精确来源。

原件 `cua-programmatic-toolkit:docs/research/control/gecko-document-location-identity-2026-10-30.zh-CN.md`。 版本 `94661399fafa18fa06dbc6a3066249d29a3a121b`。 内容摘要 `fdfa4d5b980392b3`。

[同月目录](INDEX.md)
