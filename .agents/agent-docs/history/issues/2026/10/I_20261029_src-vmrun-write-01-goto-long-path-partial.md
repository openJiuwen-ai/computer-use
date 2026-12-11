---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-01-goto-long-path-partial.md"]
---

# VMRUN-WRITE-01：RStudio Open Go To长路径替换部分执行，补充粘贴未改变值

原始问题快照 `VMRUN-WRITE-01-goto-long-path-partial`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

root审阅两文件及全包差异后，仅批准worker02独立首效，不批准01发布或自动关闭本卡。run runs/2026-10-29-macos-vm-repair-goto-selection-candidate-01，MCP前缀52bf7ddc40fe；001实际核SDK/Python/driver SHA190e与exclusive、INPUT0、KEYREF1、IDENTITY_REFUSAL1。环境macOS26.5.2、RStudio2026.10.1+239、AppKit6.9/2685.60.104。

普通SDK setup从原RStudio工作窗口打开NSOpenPanel与GoTo。005新原Element.read确认字段1023/native g9n235ktg5jn:t1024、identifier PathTextField，自动选择的旧历史值[本机路径])；该短历史值仅是初态，没有作为目标路径输入。


## 定位或复核

run为 runs/2026-10-29-macos-vm-repair-goto-diagnostic-01，client前缀 mcp-6dd4ecc4d5c3-。001现场核对新MCP进程、批准SHA 69fe5a0f…、exclusive和 COMPUTER_USE_DIAGNOSE_INPUT=1；原Go To仍为前一轮35字符partial值。

建立合法全选初态时，002对原字段3仅一次 pressKey('super+a') 报dispatched，但随后的同字段读取仍为(35,0)光标、SelectedText为空。没有把派发当作全选成功、没有重发该快捷键；此无效选区命令作为邻近现象保留，与原016粘贴无效是否同一机制尚未证明。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-01-goto-long-path-partial.md`。

[同月目录](INDEX.md)
