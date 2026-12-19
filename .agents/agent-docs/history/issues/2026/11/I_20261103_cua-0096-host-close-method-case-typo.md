---
topics: ["agent-integration", "build-runtime"]
sources: ["cua_issues:shared/issues/CUA-0096/issue.md"]
---

# 宿主关闭 helper 检查错误的方法名

原问题号 `CUA-0096`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-03。

## 现象与触发条件

真实连接有 wait_closed，遗留代码先判断 waitClosed


## 原记录的归因与证据

名称不匹配使该 helper 不等待，MCP 自己的关闭调用正确


## 证据范围

未找到该 helper 活动调用者


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:shared/issues/CUA-0096/issue.md`。

[同月目录](INDEX.md)
