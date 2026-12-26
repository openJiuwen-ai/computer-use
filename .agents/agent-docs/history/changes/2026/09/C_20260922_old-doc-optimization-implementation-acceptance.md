---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/optimization-implementation-acceptance.zh-CN.md", "document-revision:598450ff28338da5705767e6a40520dc23ee5136"]
---

# 减少模型操作负担：实施与阶段验收

研发或验收记录。日期 2026-09-22 采用Git 提交日期。

按用户“主要问题解决后，不在边界场景上继续花太多精力”的要求，本轮结束继续扩展兼容性与测试的工作。已经实现并取得针对性行为证据的内容包括：无障碍树结构与局部继续读取、元素输入准备与正常输入转换、跨窗口元素及后续按键路由、已确证辅助进程的窗口发现与身份保持、多窗口总览和独立窗口截图。最近修正的窗口目录合并也已通过原生及 ReAct 检查；最新构建、类型和接口示例检查、103 项 TypeScript 测试、原生规则检查通过。相关 ReAct 调用、返回和图像已逐项审阅。

这是本轮实现的收尾，不是全部任务成功或任意应用兼容的结论。以下问题保留，后续按实际任务需要再处理：

## 机制与选择

更新：2026-09-21。对应优化方案。本轮核心优化收尾；通用测试窗口通过不代表 OSWorld selected 或所有应用已经通过。下文按时间保留诊断与验收记录，其中“继续”“待复验”等描述是当时状态，当前范围以本节为准。

同一个 AX 控件有“对宿主呈现的 PID”和“实际实现控件的 PID”。原生诊断 .artifacts/file-panel-input-1789909781516/native-receivers.txt 显示，文件面板控件的公开 PID 是宿主进程 1860，实际 PID 是系统面板服务 1867。已有实现根据宿主 PID 发送键盘，因而宿主收到了事件，承载内容的进程没有得到有效输入。

## 验证及边界

新增 App.drag({fromX,fromY,toX,toY})，语义为同一窗口 PNG 内的左键直线拖动。SDK 和后端均校验参数，使用已有观察、窗口归属与桌面模式；后端预先创建按下、连续移动和抬起事件，途中检查取消与窗口变化，在可控中断时尝试释放本次按钮，不重放已发送的部分动作。没有应用名分支，没有额外激活点击或模式切换。接口、协议、类型示例及 Skill 已同步为 16 个公共方法、12 种通信命令，MCP 工具数量不变。

新增 DragProbe 与 npm run test:drag，设计上检查普通原生滑块、隐藏 AX 的滑块、非法参数及窗口中途移动后的释放。首次运行 .artifacts/drag-1789985107311 在 readApp 阶段遇到登录窗口位于前台，尚未发送拖动。功能、实际释放及 ReAct 轨迹均未验证；没有重启桌面检查，也没有请求用户解锁。

原件 `cua-programmatic-toolkit:docs/optimization-implementation-acceptance.zh-CN.md`。 版本 `598450ff28338da5705767e6a40520dc23ee5136`。 内容摘要 `dd4a8b752f4715cf`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/598450ff28338da5705767e6a40520dc23ee5136/docs/optimization-implementation-acceptance.zh-CN.md)

[同月目录](INDEX.md)
