---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/architecture/read.md", "document-revision:bbb8718e09fab28de008577a634adc79e294d014"]
---

# 无障碍树观测链路：从操作系统到模型

设计或调查。日期 2026-10-08 采用Git 提交日期。

本文描述 v4（发布版本 0.0.1）的观测链路。实际支持与尚未解决的问题见当前状态。原生后端包括 macOS 和 Windows，公共观察层使用 TypeScript。以下 AX 采集细节针对 macOS；Windows 使用 UIA、EnumWindows 与 PrintWindow，见Windows 后端。Linux 尚未实现。

原生层负责事实采集和操作绑定。文本展示不再由 Swift 生成；无障碍节点也不直接作为公开对象返回模型。SDK 的 state.text 始终是本次范围的完整文本，不是 diff；“完整”不代表整份文档、所有离屏节点或全部窗口都已展开。

## 机制与选择

SDK 存储和返回完整观察。MCP 的 ObservationPresenter只对实际交付给模型的基线计算差量，未输出的内部读取不推进基线。

同一调用中同窗口连续读取合并为最后一次；在动作回执前输出此前待呈现的观察，在调用末尾输出剩余观察。显式 print(state.text) 返回完整文本，并对能够确认的重复输出去重。

## 验证及边界

截图是独立观察，不通过 OCR 伪造 AX 节点。窗口 screenshot 建立对应窗口坐标；overview 只提供多个窗口的空间背景，不能直接当作 App.click 坐标。MCP 在后置反馈中按需发送图片，也允许显式 printImage；坐标输入以先前工具调用已返回的当前 App 窗口图为依据，仅取得字节或打印旧图不建立坐标。ReAct 宿主按所选模型协议适配消息位置。

诊断日志记录完成的完整观察及命令结果，可与模型实际收到的工具输出分开检查。调试时先确认原生观察是否包含事实，再检查公共整理、文本、呈现基线和消息适配，不把模型没收到信息一概归因于应用 AX。

原件 `cua-programmatic-toolkit:docs/architecture/read.md`。 版本 `bbb8718e09fab28de008577a634adc79e294d014`。 内容摘要 `00f771fb62e41574`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bbb8718e09fab28de008577a634adc79e294d014/docs/architecture/read.md)

[同月目录](INDEX.md)
