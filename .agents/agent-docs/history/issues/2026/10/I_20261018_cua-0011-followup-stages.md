---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261018_cua-0011"]
sources: ["cua_issues:windows/issues/CUA-0011/issue.md#L39", "cua_issues:windows/issues/CUA-0011/issue.md#L45"]
---

# [Windows] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树 · 调查与处置补记

原卡 `CUA-0011` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 候选交接（2026-10-18 13:57）

原段落标明的日期。

C5 已冻结、安装并登记到正式 MCP 配置，优化端自测完成；当前聊天实际 MCP 进程仍为 C4。按 README 将本项交给测试端，状态 verifying，重连/重启并核对 C5 后再独立验收。三轮 Outlook 重置回归和三次腾讯背景/美颜页切换读取没有复现原树异常；腾讯第二次操作前出现的真实摄像头告警另记 CUA-0012，没有删除或混成读取通过。证据：evidence/20261018-candidate05-app-regression/manifest.json。

2026-10-18 16:16 流程调整：用户要求后续直接调用代码验证，无需更新插件或重启 Codex。测试端可从已固定的候选源码启动独立 SDK／MCP 进程并核对实际模块和驱动，按本项原条件独立复核。上段重启要求由此替代，历史 C5 证据保留；状态仍为 verifying，不以入口检查代替本项验收。

原件 `cua_issues:windows/issues/CUA-0011/issue.md#L39`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。当前生产采集器短期限 8 断言通过；C5 记录的 29 个产品源文件在 C6 中仅 query.py 不同，读取与 UIA 事务实现一致。继承 C5 Outlook 三次新环境和腾讯同会话三次页面实效，明确未在本批重跑该业务流程。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0011/issue.md#L45`。

[原记录 · \[Windows\] 剩余文本预算低于 UIA 事务下限时设置无效超时值，丢失整批无障碍树](I_20261018_cua-0011.md) · [同月目录](INDEX.md)
