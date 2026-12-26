---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/experience/workflow-record-replay-research.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# GUI 工作流录制与重复执行调研

研发或验收记录。日期 2026-10-12 采用Git 提交日期。

目前最值得参考的是 pywinauto_recorder 的层级定位与代码产物、Playwright 的运行时重新定位和等待、OpenRPA 的元素查询与动作分离。macOS 的 Open Record/Replay 很适合参考录制证据的组织方式，但其公开流程尚不能直接提供可靠的自动回放引擎。

一次成功轨迹通常只证明：某些动作在当时的窗口、焦点、数据和时序下成功。要复用，至少还需要表达目标如何重新找到、开始时需要什么状态，以及什么时候可以继续。录制器本身不能从一次演示推断出所有这些条件。

## 机制与选择

调研日期：2026-09-28。范围是桌面与浏览器 GUI 的录制、定位、等待和回放，重点关注第二次执行的稳定性。依据官方文档、论文和部分实现源码；没有安装运行这些第三方项目，也没有在本轮重新执行培训通知任务。下文对当前代码的分析不等于本次失败日志的最终诊断。

UIPath 按窗口、容器及控件的名称/类型表达目标，也能用上下文减少公共路径重复。播放器的 find() 解析路径；_find() 在超时内查找并区分零个、一个和多个候选。Smart mode 可以借助同一行的另一个唯一元素消歧。其鼠标路线最终依据当前控件矩形计算点击位置。

原件 `cua-programmatic-toolkit:docs/research/experience/workflow-record-replay-research.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `b558011562155d52`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/research/experience/workflow-record-replay-research.zh-CN.md)

[同月目录](INDEX.md)
