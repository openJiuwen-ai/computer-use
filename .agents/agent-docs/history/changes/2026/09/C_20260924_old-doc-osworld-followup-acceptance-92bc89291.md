---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/osworld-followup-acceptance.zh-CN.md", "document-revision:0b95460b8f1f54a7a74824c6cf46d528264ff23e"]
---

# OSWorld 后续修复与复测

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

2026-09-24。本记录接续十题验收，使用相同的 ReAct Agent、配置中的 deepseek-flash 和 macOS shared 模式。尚未全套通过。 本轮先处理真实轨迹暴露的观察、窗口选择及输入问题；成功的产物检查、桌面约束和输入机制验证分别报告。

通过 prepare-selected.mjs 从各题 README 指定的源文件准备独立目录，共十题、十一份输入。证据根目录为本机被忽略的 .artifacts/osworld-goal-20260924/，包括输入来源 manifest、每次模型请求/响应、工具代码、截图、运行统计和 before/after 副本。模型解题使用 Computer/App/Element；独立评分程序只读产物，不向模型提供解题数据。

## 机制与选择

以下提交分别对应本轮轨迹暴露的机制，未增加模型侧恢复步骤：

## 验证及边界

ta[已省略凭据] 使用 deepseek-flash/shared，自然完成 58 次调用、312.579 秒，5 次外层工具错误，另有 4 个操作错误由脚本捕获。全部调用及 11 张不同 PNG 已逐项审阅。开始时，两份字节与原件相同的任务副本已经在新的 Writer/Calc 进程中打开，Calc 初始视口可以看全 A:L；Agent 首次写入前核对了两份精确 Document URI。预打开及窗口准备不是本轮 Agent 自行完成的步骤，不能直接与旧轮总耗时比较。

模型通过 Find 定位 Main Results，使用元素级 super+F12 打开插表对话框，设置 12 列、2 行，逐格填写表头与 GPT-4 行。AX 原始浮点值与截图中四位小数的显示值被正确区分，0.0000 等尾随零保留。首次表头输入后，Tab 触发正常首字母大写；模型临时关闭 AutoCorrect → While Typing，重写为原始小写，完成后重新读取菜单确认恢复为原先的 ✓。这与旧轮 mode/los 尾字串格不同，本轮没有观察到尾字丢失或延迟进入下一格。

原件 `cua-programmatic-toolkit:docs/osworld-followup-acceptance.zh-CN.md`。 版本 `0b95460b8f1f54a7a74824c6cf46d528264ff23e`。 内容摘要 `6d4359e2346a973f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/0b95460b8f1f54a7a74824c6cf46d528264ff23e/docs/osworld-followup-acceptance.zh-CN.md)

[同月目录](INDEX.md)
