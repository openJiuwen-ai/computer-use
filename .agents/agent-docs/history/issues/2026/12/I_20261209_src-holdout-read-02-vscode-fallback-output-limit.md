---
topics: ["window-observation", "agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/HOLDOUT-READ-02-vscode-fallback-output-limit.md"]
---

# HOLDOUT-READ-02: VS Code 展示降级膨胀后 MCP 丢失整次观察交付

原始问题快照 `HOLDOUT-READ-02-vscode-fallback-output-limit`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决（D13-004／D13-008原两场景，2026-10-28；极限预算兜底由机制测试覆盖）。2026-10-28 holdout round 结束后的离线诊断；不作为该固定 round 的预先修复输入。D13-004 最终任务通过仍保留本问题；D13-008 目标冲突未确认另见 HOLDOUT-STATE-01。初次诊断仅离线；后续源码修复与实机验收见文末。原始 runs/events 未改写。

运行包 workspaces/runtimes/macos-numbers-app-handoff-candidate-20261028，macOS exclusive，SDK 0.0.1、Python 3.14.7，driver SHA256 713c42a2353e5d07de617761aff89f41fa929939a4722f4f915da6bfbd250470。以下路径均相对数据集根：


## 定位或复核

状态更新：已验证解决（原两场景）。sealed dfe在新ownedD13-004 read(both)交付15,165字节文本和一图；D13-008同次两个原scope的both交付28,315字节与两图，无Presentationfallback/Outputlimit。根核对原MCP84247响应5/8、完整路径、值2/3、文件hash未变。各case/evidence/coordinator-delivery-review.json保留独立核查。极限预算和失败兜底由机制测试覆盖，未为实机验收故意破坏UI。

已确认首次违反保留合同的Pass为 merge_owned_passive_content：把editor的staticText子节点折叠后，先前发布的visualLabelRef仍指向被消隐节点。3节点最小回归保留完整children枚举、同值含尾换行与辅助菜单动作即可复现。修复在该Pass保留visualLabelRef/_contextRefs所需的独立节点；producer同时不再把editor自身完整值子节点误认为视觉标签。validator不放宽。


来源 `cua_issues:historical/source-records/cua-dataset/HOLDOUT-READ-02-vscode-fallback-output-limit.md`。

[同月目录](INDEX.md)
