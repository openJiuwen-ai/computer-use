---
topics: ["window-observation"]
sources: ["cua-docs:normal-read-completeness-and-details-retirement-20261103.zh-CN.md"]
---

# 正常读取完整性与 read_details 退出方案

设计或调查。日期 2026-11-03 采用来源标明的日期。

证据目录：read-details-field-study-gr0tk_b6。

检查本机现有 19 份 DeepAgent 会话，共 349 次工具请求。只找到一段包含 read_details 的请求代码，但调用位于 if False 分支，没有执行。不能据此说该接口导致了 DeepAgent 打转，也不能以没有使用证明它没有价值。

## 机制与选择

日期：2026-11-03。依据：执行记录调查、当前同步 SDK 实读，以及用户随后明确的方向——未来移除 read_details，或使其几乎不被使用。该方向取代上一版长期保留并扩展详情接口的建议。下述内容分配与实施顺序仍是讨论提案；未修改项目代码。

用户进一步明确的共同约束：read() 直接面向模型，必须严格控制输出，在传达原窗口信息的同时尽可能减少 token。 信息完整性与输出成本一起验收；下文“完整”指界面语义和必要内容完整表达，不是逐项枚举所有已采集属性。退出 read_details 不能演变成把它的内容整体搬进普通 read。

原件 `cua-docs:normal-read-completeness-and-details-retirement-20261103.zh-CN.md`。 内容摘要 `a8dcf4f50091fe25`。

[同月目录](INDEX.md)
