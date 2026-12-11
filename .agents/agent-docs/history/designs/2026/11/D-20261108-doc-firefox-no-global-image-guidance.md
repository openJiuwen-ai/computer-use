---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D03-022/attempt-002/evidence/firefox-no-global-image-guidance.zh-CN.md"]
---

# D03-022 截图提示与会话输入策略

设计或调查。日期 2026-11-08 采用来源文件或批次日期。

D03-022 attempt-002 的只读操作员准备通过实际 MCP 观察了私有 Firefox 159.0.1 本地页面。已归档的 SDK 为 515904f6048b92b75176a42bf9c54b0cedc52bc5，原生驱动 SHA-256 为 2168d4a5cf2110d7d2371e0876daa8a99faf68a9b267c64eec57102abe440c75。归档原生日志第 1、5、7 行分别记录 session、connection、protocol_hello 的 globalInputAllowed=false。读取没有派发输入。Firefox 条款横幅阻挡了任务准备，测量 Actor 未启动。

公开 MCP 结果 的 response.content[2].text 和 response.content[3]._meta.computer-use.caption 均给出窗口 0、2 的截图坐标及 App 点击示例，两处又同时显示 Global click (explicit): computer.click(target=p)。PNG 为 1280×738，SHA-256 187152d41600e13e1f4322d9bb8f0ab7a9ad829a7cd7962b8a0cae1deb724956。原生归档清单 给出日志完整性摘要。

## 机制与选择

MCP worker 启动时通过 disable_global_input_for_process() 设置单向的宿主上限。它同时约束公开命名空间中的 computer 和随后创建的 Computer。截图提示由 computer_use_engine/client/images.py 的 _point_hints 从图像来源构造。旧逻辑对窗口和桌面都固定生成全局点击示例，坐标绑定和交付确认各有独立数据。MCP 的 emit_image 通过同一构造器产生相邻文字与 PNG 元数据，随后协调各点位是否仍可用。

独立候选 7319af1d34f4b14bbf6b0b3eb4f93fa8ea0b5324 读取既有宿主上限，只在禁用时移除这两个来源的全局点击示例。窗口 App 点击、点位构造、窗口引用、区域和图像交付维持原有行为。静态 API 说明仍列出可用时的全局输入用法，它与实时截图提示分开。候选没有改执行、输入权限、驱动或公开签名。选择宿主策略是因为提示中的接收者是该命名空间的 computer。

## 验证及边界

新增真实 MCP worker 子进程回归覆盖启用及锁定策略，逐一检查窗口合成图、桌面图、过期图的相邻文字和图片元数据。基线锁定用例失败，启用用例通过。候选窗口、桌面和授权相关套件通过 60 项与 12 个 subtests。包含 Agent 的完整 Python 单测通过 2130 项与 147 个 subtests，输出 16 条第三方依赖警告。两处改动文件的 Ruff 诊断数量和类型与基线一致。

另以归档实际 PNG 和公开坐标信息在主机离线重建注册图像。生产格式器在启用策略时逐字重现两处归档 caption，在锁定策略时每处精确移除一行全局点击。离线重建使用归档公开坐标，实际原生过程以先前归档为准。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D03-022/attempt-002/evidence/firefox-no-global-image-guidance.zh-CN.md`。 内容摘要 `8d557bb7526447e3`。

[同月目录](INDEX.md)
