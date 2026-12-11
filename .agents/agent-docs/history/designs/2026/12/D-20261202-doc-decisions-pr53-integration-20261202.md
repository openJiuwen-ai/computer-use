---
topics: ["agent-integration", "verification"]
sources: ["cua-docs:decisions/decisions-pr53-integration-20261202.zh-CN.md"]
---

# Decisions 对齐公共 develop 与 PR #53 的实机验收

设计或调查。日期 2026-12-02 采用来源文件或批次日期。

2026 年 12 月 2 日，本地 decisions 分支验收提交为 641784e19d70。从 Python SDK 和真实 stdio MCP 两个入口运行了 app.delegate()。文本读写、系统设置侧栏导航、AX 缺项时通过截图点击三条路径均完成，并通过独立读回核对了结果。

GitCode 复核时 PR #53 仍为 open。公共 develop 指向 dad5695b7d39，PR 头为 e10a6b01aee0。前者是后者的祖先，Git 计算的合入结果和 PR 头的文件树均为 2f7527e4da55698b39b046733cae045c75ed6fbe。本地合入提交 497fb377 含原 Decisions 历史和该公共提交，并适配新的 App、原生读取及 MCP 接口。公共分支若发生后续变更，需按新的实际提交核对。公共 PR · 远端状态记录

## 机制与选择

无障碍行名称在候选生成处丢失。 系统设置同一帧里，普通读取给出 row 外观，旧候选只有 row [in 边栏]。Decisions 只读了原生节点自己的名字，漏掉 SDK 在展示时根据关联文字生成的名称。现在从该帧已经准备好的投影取得名称，用原发布编号和原绑定执行。静态文本、相邻无名行和控件实际值保留原身份。树末尾的屏外采集说明也作为上下文字段交付，模型在默认 1,600 字符预览中即可获知需要滚动。行名回归修复前 · 采集说明回归修复前 · 候选生成

截图链路遗漏了 OCR 请求和合成后的文字。 委托的截图读取绕开了普通 SDK 启用 OCR 的作用域。实机上即使原生窗口识别到 4 行，另一个图层加入后，合成截图的顶层元数据也会丢失这 4 行。现在仅在模型选截图时请求原生 OCR；合成器依据实际绘制矩形变换文字坐标，按叠放顺序和透明度保留可见文字。MCP 缩放展示时，候选及操作点使用同一份原始画布。对于明确指定用截图点击的任务，提示词也表明应先取图再选图中区域。原窗口与合成图对照 · 真实区域点击 · 合成器

## 验证及边界

后端为 deepseek-flash，使用 Responses，reasoning.effort=none。抽查并汇总的实机请求均报告 0 个 reasoning token。macOS 驱动以 COMPUTER_USE_MACOS_DRIVER=parent 构建，权限查询的辅助功能、输入和录屏均为真。SDK 实验禁用全局输入。下表为单次委托的墙钟时间，从调用 delegate 开始，到它返回为止。每次还另外读回应用做验收。权限查询 · SDK 验证程序

订单 A123 的运单号跨页填写 · 6 · 3.76、3.87 秒 · 打开发货页，将字符串 001739 原样写入 Waybill，重读字段仍含两个前导零。记录

原件 `cua-docs:decisions/decisions-pr53-integration-20261202.zh-CN.md`。 内容摘要 `ec2822bcb2b0bd0c`。

[同月目录](INDEX.md)
