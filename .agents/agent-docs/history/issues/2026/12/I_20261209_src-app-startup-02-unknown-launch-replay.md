---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/APP-STARTUP-02-unknown-launch-replay.md"]
---

# APP-STARTUP-02 — Unknown launch is replayed by a later read of the same App

原始问题快照 `APP-STARTUP-02-unknown-launch-replay`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决并合入664f376c（原候选3fe6e167）；3fe6e167已用原unknown协议回执固定公开API重复启动机制，9故障/边界场景绿；01一次正常原App.read首效返回树图。不推断原RP-QGIS-SETUP-01的30秒内部原因。

新增确认的SDK偏差：未改既有observation-launch-uncertain协议fixture，通过真实公开Computer/App同对象连续两次read(both)。第一次unknown后AppState.running=None；根据错误建议再只读一次，会发第二个launch_application（请求9→19），仍未保留scope。原黑盒与wire已封于R/existing-unknown-recovery-{probe.json,wire.jsonl}。这是SDK把后续观察重新当成启动，不是原模型已重放的事实。


来源 `cua_issues:historical/source-records/cua-dataset/APP-STARTUP-02-unknown-launch-replay.md`。

[同月目录](INDEX.md)
