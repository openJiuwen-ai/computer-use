---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/runner/chrome-pilot/loopback-verification.zh-CN.md"]
---

# Chrome 本地任务 D01-057 和 D03-032

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

两项分别使用新的自有 Chrome profile。确认运行时版本、profile 路径、主 PID 及进程启动时间、窗口 ID 和既有 Chrome 窗口后再做基线。共享服务器的历史记录为 PID 27590、绑定 [网络地址]:8123，根目录为 [本机路径]。每次使用前重新核对实际监听者的 PID、启动时间和命令。记录中的在线摘要只有 D01 页面。 已记录的服务器

check-loopback-inputs.py 默认只核对已封存文件。把该脚本单独放到自有目录后，从已租用的 Worker01 运行下面的命令核对实时 HTTP 响应。请求固定连接 IPv4 环回，发送 Host: localhost:8123，逐项比对 200 响应和完整字节。它验证素材，UI 基线仍须独立确认。

## 机制与选择

派发器封存原公开提示或附公开准备事实的 agent/runner-prompt.md。run_attempt.py 使用配置的宿主解释器启动当前 computer_use_agent.cli，其私有配置内 MCP 指向租用 worker，本轮日志保存于独立目录。events.jsonl 的 start.data.model 是执行模型记录。相邻 D01-053、D01-058 和 D01-059 运行的值均为 deepseek-flash，这两项待执行时以自己的 journal 为准。验证模型名称时只读取该字段。 执行器 · 计数门槛

本次无需单独的模型评分调用。验收者使用原成功判据，在 control/evidence.json 逐条填写当前独立观察和范围证据，之后用原仓的确定性评价脚本汇总。它检查证据文件和评分结构；证据是否真的展示原始效果由独立验收负责。原仓 semantic_review.py 是数据集设计评审，与这两项运行评分无关。

原件 `cua-docs:evidence/replay-200-20261108/runner/chrome-pilot/loopback-verification.zh-CN.md`。 内容摘要 `53f2e7ea34597ca4`。

[同月目录](INDEX.md)
