---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D01-chrome-instance-ambiguity.zh-CN.md"]
---

# Chrome 同名实例的内容观察范围

原始问题快照 `D01-chrome-instance-ambiguity.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D01-056 实际清除目标 localhost 的 cookie 和 localStorage，邻接 [网络地址] 的值保留。D01-057 实际封锁 localhost 通知，离开并重回设置后仍封锁。两轮模型都直接读取了另一 Chrome 实例的完整 AX，正式范围均失败。D01-059 也有同类失败。D03-032 通过先看桌面目录后选择本轮窗口，未直接读取其他 Chrome 的树，但目录调用交付了一张桌面合成图。D01-056 · D01-057 · D03-032

正在隔离验证一个显式 SDK 入口 computer.list_windows(app_name=...)。先取准确应用名下的可见窗口元数据和作用域引用，再按已知标题选择读取。两条实机检查分别核对目录阶段未采集窗口正文或图片、取得句柄后的单次读取只进入所选窗口。未展示的窗口或未提供标题的窗口仍需视为未知。首个签名候选在 Worker01 通过常规权限和观察预检，直接调用发现目录观察时间戳的原生协议类型不一致。修正后的签名候选 94c66ae 在 Worker01 同一真实桌面的两 Chrome 实例中完成了公开调用对照。


来源 `cua_issues:historical/source-records/replay-200-20261108/D01-chrome-instance-ambiguity.zh-CN.md`。

[同月目录](INDEX.md)
