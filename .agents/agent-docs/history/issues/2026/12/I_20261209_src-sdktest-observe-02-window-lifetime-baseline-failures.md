---
topics: ["window-observation", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/SDKTEST-OBSERVE-02-window-lifetime-baseline-failures.md"]
---

# SDKTEST-OBSERVE-02 — Two window lifetime tests already fail at baseline43

原始问题快照 `SDKTEST-OBSERVE-02-window-lifetime-baseline-failures`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：测试故障注入合同已验证解决并精确合入 a3cae7befe0c98421613c9ce165031a4b0da6fcc；生产生命周期行为与 v5-driver fixture 未改。43b2a620基线与APP-STARTUP-02候选的旧红仍保留，未修改旧断言或放宽守卫。

新pending启动状态修复的相关回归组合共81项、13skip，包含tests/integration/sdk/test_native_client.py的两条失败：test_dialog_disappearing_during_read_never_publishes_it_as_a_current_member因fixture v5-driver.py nodes对gone-node索引KeyError，driver退出使inspect报effectpossible；


来源 `cua_issues:historical/source-records/cua-dataset/SDKTEST-OBSERVE-02-window-lifetime-baseline-failures.md`。

[同月目录](INDEX.md)
