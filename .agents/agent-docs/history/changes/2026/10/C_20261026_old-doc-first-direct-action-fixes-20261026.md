---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/first-direct-action-fixes-20261026.zh-CN.md", "document-revision:593dbc1877f97ede6d49063d718c351ee6c04fb9"]
---

# 首次直接操作问题修复与复验（2026-10-26）

研发或验收记录。日期 2026-10-26 采用来源文件或批次日期。

修复目标是本轮一小时调查的五个具体机制，不将后续恢复路线记为原操作通过。原失败与对照限制保留在调查账本。本轮由主 Agent 串行实机验收，三个离线工程子 Agent 分别实现传输、选区事实和单元格编辑器机制；桌面输入没有并行派发。

截至2026-10-27，五项已定位机制均已完成定向修改、机制回归及下述原操作实效。另发现一次进入编辑手势前的指针准备失败，单独保留为 CONTROL-034，尚未定位或修复；本轮不表示所有后台初态或整体GA通过。

## 验证及边界

公共写入315项、MCP45项、展示147项通过；选区228项相关回归及28项架构检查通过（范围有重叠，不累加成独立总数）。原生Click／Pointer／TextSelection／CurrentReceiverEvidence／ApplicationRegistration邻路回归通过；最终首次扩宽证明、生产准备入口和ObjectIntent三组及17项架构／键盘检查通过，见 native-regression.log、calc-first-width-native-tests.log。最后构建与仓库检查通过。

本轮所有独立源码MCP均reset并close，捕获结束；通用夹具按自有PID终止或240秒计时正常退出，未清理其他任务的进程；本轮临时防休眠会话72418已释放。WPS合成搜索文字已清空，失败的未发送Calc编辑已取消，成功标记留在自有未保存草稿中；没有提交业务搜索或会议。已通知恢复桌面操作。当前main工作区包含既有无关改动，本轮没有提交或推送。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/first-direct-action-fixes-20261026.zh-CN.md`。 版本 `593dbc1877f97ede6d49063d718c351ee6c04fb9`。 内容摘要 `5012d62dd1e9660f`。

[同月目录](INDEX.md)
