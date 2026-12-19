---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/examples/training-notification-experience/acceptance.md", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# 高层应用经验验收

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

> 以下是原 TypeScript 实现的历史实机记录；所列 Node 命令已随旧实现删除。当前 Python 工作流回归见使用说明，不能把历史结果当作本次 Python 的实机验收。

日期：2026-09-24。最近 ReAct 会话 2026-09-24T07-55-12-630Z-2a18a838-bd66-49b6-bcd2-f9a884d6832f 第 11 次调用已新建空白笔记，但 AX 焦点成功后粘贴未生效。根因是原来的文本区 click() 实际只做焦点准备；AX 焦点报告不能证明原生窗口与编辑器已能处理粘贴。后台真实鼠标点击后同样的粘贴成功，原失败笔记已补齐并精确读回 167 字符。

## 机制与选择

修复在通用 macOS 后端：对没有原生点击动作的 AXTextArea，已确认可见位置、归属与命中关系时发送真实鼠标单击，不因已有 AX 焦点跳过点击。不按 Notes 名称特判，不增加校验或重试流程，不改变 focus() 和直接输入的语义。经验包仍执行新建、点击编辑器、粘贴、读回。

## 验证及边界

根经验索引已切换至 training-notification-v2/，保留 Calculator 及旧版本文件。入口 JavaScript 不覆盖已有导入地址；Agent 重读索引后 import 新地址并 create 即可，经验自动生成仍关闭。

从仓库之外的工作目录启动真实 MCP，三次调用均通过：发现并导入新版接口（约 0.09 秒）、readTable() 读取原名单 A1:I22 / 21 人（约 7.2 秒）、findSent() 对不匹配正文返回 null（约 4.1 秒）。调用结果记录于上述本地证据目录的 mcp-*.json。

原件 `cua-programmatic-toolkit:docs/examples/training-notification-experience/acceptance.md`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `06c696bef8c456e2`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/examples/training-notification-experience/acceptance.md)

[同月目录](INDEX.md)
