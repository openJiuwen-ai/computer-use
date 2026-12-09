---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261019_cua-0012"]
sources: ["cua_issues:issues/CUA-0012/diagnosis.md"]
---

# [macOS] 美图系统文件面板路径定位后，双方窗口观察超时，项目会话保护退休 · 定位

CUA-0012 的定位。编目日期 2026-10-19 采用来源登记日期。

25 Return对应exec299内2063 key_sequence（foreground=false），213ms返回dispatched/application effect unconfirmed；2064 finish cleanup complete。null executionId诊断位于该派发start/end之间：presenter22099/41238→recipient22581/focused responder；不据此归为CUA9同根或判错接收者。

26首先2066 surfaces耗21.577秒后返回5个native窗口、全部accessibility=false/focusedWindow=null。之后2069主“打开图片”窗口捕获880×448成功，另3个overview捕获成功；它们各自清理完成。屏幕共享window41238中断-3815诊断后仍有成功捕获，不能把它认作最终超时原因。

最终2085是post-capture surfaces目录复核，不是正文或Return。5729ms预算耗尽后取消，750ms清理宽限仍无terminal，connection关闭、观察失效；旧driver11707未在1000ms退出宽限结束，forced exit。exec300随后在CallLifecycle退休入口立即拒绝Computer.read，没有再次native派发。项目错误effect possible是连接未知清理的保守分类，不证明该目录读实际改变了界面。

来源 `cua_issues:issues/CUA-0012/diagnosis.md`。

[原记录 · \[macOS\] 美图系统文件面板路径定位后，双方窗口观察超时，项目会话保护退休](I_20261019_cua-0012.md) · [同月目录](INDEX.md)
