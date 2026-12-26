---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/ENV-AUDACITY-01-microphone-startup-prompt.md"]
---

# ENV-AUDACITY-01：首次启动麦克风许可

原始问题快照 `ENV-AUDACITY-01-microphone-startup-prompt`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：环境提示已处理，原启动错误保留。

Audacity4.0.1启动时出现系统麦克风许可，首轮未进入ready状态；本轮仅处理本地WAV，无录音需求。History03在Root明确授权后，根据当次Desktop对该准确提示点击一次Don’t Allow，FIRST Desktop确认提示消失。原Audacity进程继续存活，未重发launch。该全局鼠标操作独立计入setup，不能记为History核心的指针派发。


来源 `cua_issues:historical/source-records/cua-dataset/ENV-AUDACITY-01-microphone-startup-prompt.md`。

[同月目录](INDEX.md)
