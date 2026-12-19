---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/v3-implementation-progress.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# v3 实现进度

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

v3 的核心接口和 macOS 实现已完成，主要机制与代表任务已有实际成功证据。下列结论综合各阶段记录，不把后来的成功覆盖早先失败，也不把一个模式的结果当作另一个模式通过。

窗口与目标生命周期：同名双窗口的绑定输入、跨窗口 Return、稳定 Element、旧文本快照、关闭/重启后失效，以及运行实例发现/选择已验证。辅助进程在有/无 AX 情况下可发现和读取，原应用绑定可继续使用；已知归属与未知关系分别展示。

## 机制与选择

SDK 首次命令前通过 hello 确认 v3、实际桌面模式、必需能力和请求预算；不匹配时不发送系统操作。每次请求携带后端 session、递增安全整数 id 和 timeoutMs，响应必须属于相同会话和请求。

保留十三个严格类型化的内部命令，共享信封和生命周期，不为操作族增加第二层分派。模型接口没有新增配置或方法。

## 验证及边界

辅助进程的有/无 AX 两条操作链，以及区域/坐标滚动通过实际效果检查；三轮 shared 桌面采样均保持前台、鼠标、修饰键、剪贴板不变。修正滚动夹具少计一次合法请求的问题，原本的视口和无关区域断言保留。exclusive 通过普通滑块的 App.drag、隐藏 AX 滑块的 Computer.drag，以及窗口移动时停止拖动并释放鼠标。

shared 普通滑块仍不移动，未用改模式或写 AXValue 掩盖。exclusive 的 App 窗口路线也暴露了错误说明问题：无 AX 命中时，仅凭重叠的窗口矩形就声称控件被遮挡。现改为 input_unavailable，明确无法确认归属，并给出 Computer.read 观察完整桌面后的显式路线；不自动扩大 App 意图或重放。设计与当前接口文档同步。细节和失败证据见虚拟机验收记录。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/v3-implementation-progress.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d0d2cdb768b94ca2`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/v3-implementation-progress.zh-CN.md)

[同月目录](INDEX.md)
