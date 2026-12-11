---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/v4-py/read.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# 无障碍树观测链路：从操作系统到模型

设计或调查。日期 2026-10-23 采用Git 提交日期。

> 历史快照：2026-10-12 从 b3f8381 保存。正文包含 v4-py／协议 3 以及迁移期补充，不代表当前默认实现。现行说明见总体设计。

本文是总体设计的读取子文档，保留 v4 的观测链路记录。当前 v5 原始事实与公共 Python 展示见 执行 SDD，本页旧链不再是默认入口。实际支持与尚未解决的问题见当前状态。本文具体介绍 macOS 采集；公共观察层使用 Python，Linux/Orca 也采用同一协议和展示层，Windows 已新增 C# 后端，使用 UIA、EnumWindows 与 PrintWindow，见后端说明；其 Python 宿主适配尚未完成。

## 机制与选择

SDK 存储和返回完整观察。MCP 的 ObservationPresenter只对实际交付给模型的基线计算差量，未输出的内部读取不推进基线。

同一调用中同窗口连续读取合并为最后一次；在动作回执前输出此前待呈现的观察，在调用末尾输出剩余观察。显式 print(state.text) 返回完整文本，并对能够确认的重复输出去重。

## 验证及边界

截图是独立观察，不通过 OCR 伪造 AX 节点。窗口 screenshot 建立对应窗口坐标；overview 只提供多个窗口的空间背景，不能直接当作 App.click 坐标。App 图片通过显式 printImage 交付，Computer.read 自动呈现桌面图；动作后没有自动读取或图片反馈。坐标输入以先前工具调用已返回的当前 App 窗口图为依据，仅取得字节或打印旧图不建立坐标。ReAct 宿主按所选模型协议适配消息位置。

诊断日志记录完成的完整观察及命令结果，可与模型实际收到的工具输出分开检查。调试时先确认原生观察是否包含事实，再检查公共整理、文本、呈现基线和消息适配，不把模型没收到信息一概归因于应用 AX。

原件 `cua-programmatic-toolkit:docs/archive/designs/v4-py/read.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `7ce55ca07e56d38b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/archive/designs/v4-py/read.md)

[同月目录](INDEX.md)
