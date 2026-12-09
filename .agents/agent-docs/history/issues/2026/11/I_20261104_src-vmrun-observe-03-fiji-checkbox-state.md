---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-OBSERVE-03-fiji-checkbox-state.md"]
---

# VMRUN-OBSERVE-03：Fiji3DViewer复选框AX与截图状态冲突

原始问题快照 `VMRUN-OBSERVE-03-fiji-checkbox-state`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用或系统；归因证据：已确认。

新独立Fiji多轮batch/direct对24个确切checkbox在原生CFNumber即全0且Title/label缺失，PNG有三项勾选，raw→facts→展示忠实。已定位原生提供侧状态/标签失真，不是Python把on改off。


## 定位或复核

状态：本轮自有开发复验已完成，未发现 SDK raw→facts→展示失真；24个原生值即为0、缺少标签，与实际图3项勾选冲突。OpenJDK源码支持提供方解释，未证安装二进制运行分支。无SDK补丁；旧D16-044原因仍未知，原问题未按修复关闭。

事实：D16-044 Add通道复选框截图勾选而树显示未勾；阈值Apply也有相同表象。未为对齐观察而补写这些控件；尚未知是抓取不同时间、Java状态映射或实际冲突，保留不确定性。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-OBSERVE-03-fiji-checkbox-state.md`。

[同月目录](INDEX.md)
