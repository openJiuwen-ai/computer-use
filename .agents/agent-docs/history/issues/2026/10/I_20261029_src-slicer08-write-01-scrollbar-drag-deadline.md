---
topics: ["input-routing", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/SLICER08-WRITE-01-scrollbar-drag-deadline.md"]
---

# SLICER08-WRITE-01：文件选择器滚动条拖拽部分派发后超时

原始问题快照 `SLICER08-WRITE-01-scrollbar-drag-deadline`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

协调者批准后的 runs/2026-10-29-macos-vm-repair-drag-candidate-01 使用候选 driver 514f3368…、新 MCP 与夹具进程（PID1897）；夹具 binary SHA-256 c10efe0aa730068ca321dd10761b15ccb6958dad9de139aa284492cd694f10ef 与旧样本归档逐字节相同，Swift SHA667a476b…与 unrelated-tree marker 均不变。

原生 execute45 为 2220.27ms，剩余期限 29759ms（原30s总调用合同未改）。完整63 post = move1/down1/dragged60/up1，最后 drag 与 up 都位于原图映射请求终点 (840,531)，sequenceEnded returned/release1、cleanup complete。实时 AX 目录仍查询129次，累计777.27ms、平均6.03ms；checkConditions126次、hit/readiness各62次，未减少最终检查或缓存目录结果。


## 定位或复核

b226跨文档当前归属证明窄修正已合入3c8de234，并与Desktop证据修正组合至70ad6fb2。原目标/CG窗口/当前模态/每事件命中与30秒期限、配对释放及禁止重放保留；独立文档排除只消费同次查询的正向关系，不把缺失当作无模态。8组原生及随后11组组合回归、架构/公共协议检查与构建封包通过。最终68e54包的一次原Slicer复验单已批准，旧6548/49f/391记录不冒充最终组合GUI结果。

独立 run runs/2026-10-29-macos-vm-repair-slicer-drag-integrated-01 使用未修改的同一49ec/767c集成包、exclusive、pointer timing=1；首调用001在guest实际assert驱动哈希。Slicer官方恢复后现有PID1446、版本5.6.2、已加载volume。没有重新启动、触发Manual、改变Slicer业务数据，也未输入Inkscape或宿主桌面。


来源 `cua_issues:historical/source-records/cua-dataset/SLICER08-WRITE-01-scrollbar-drag-deadline.md`。

[同月目录](INDEX.md)
