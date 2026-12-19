---
topics: ["build-runtime", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-KEEPASS-01-single-instance-handoff.md"]
---

# VMSETUP-KEEPASS-01：测试启动请求未隔离 KeePassXC 单实例

原始问题快照 `VMSETUP-KEEPASS-01-single-instance-handoff`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：环境与参考工具；归因证据：已确认。

测试准备误把open-n当作应用自身单实例隔离，应用未生成新进程；构造前独立配置SingleInstance=false后两次新PID/新库路径均验证，根因属于测试启动隔离，不是SDK向旧PID投递GUI输入。


## 定位或复核

状态：新自有实例已实际隔离并正常退出；首次转交对旧界面的实际影响仍未知。关联 KEEPASS06-01，不改变原元素点击未解决的结论。

2026-11-04 接续开发复现时，会话 10a82757591f 的 001 创建自有测试材料并使用 open -n 启动，002 仅发现原 KeePassXC PID3074，没有新独立实例。作者和调度者报告，应用的单实例行为可能将自有数据库打开请求或窗口提升转交旧实例；当前没有证据确认该界面效果。操作者未选择旧 App、发送 SDK GUI 输入、解锁或修改旧库。不能据此称旧界面完全未受影响，也不能将此启动请求归为项目 SDK 错目标派发。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-KEEPASS-01-single-instance-handoff.md`。

[同月目录](INDEX.md)
