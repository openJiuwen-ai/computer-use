---
topics: ["agent-integration"]
relations:
  related: ["I_20261126_cua-0029-maps-entity-choice-order-bias"]
sources: ["cua-docs:decisions/api-and-replay.md"]
---

# Decisions 接口调研与地图轨迹回放

设计或调查。日期 2026-11-23 采用来源标明的日期。

记录日期为 2026-11-23。云端接口的说明来自两家的公开文档，回放数据来自本机 Piccolo 文本模型。项目如何使用这些能力见阶段操作与交互方案。

项目 · OpenAI Decisions · TypeSafe Jev / System One

## 机制与选择

当前 Agent 配置使用 DeepSeek 官方端点和模型 deepseek-flash。在本轮测试使用的严格 JSON 输出版本中，选择 responses、完整端点 即可使用严格候选枚举。服务端接受该组合，30 个回放响应的 usage.output_tokens_details.reasoning_tokens 全部为 0。相同端点使用 high 进行对照时，每题产生 19 至 154 个推理 token。DeepSeek Responses API

另行探测同账号的 Chat Completions。填写 thinking.type="disabled" 或 reasoning_effort="none" 并使用 json_object 时，回答中没有推理内容。使用 thinking.type="enabled" 的对照产生了 40 个推理 token。当时的 Chat 适配器发送 response_format.type="json_schema"，该端点此次返回 HTTP 400。Responses 适配器测试成功，原有 Agent 默认配置保持原值。DeepSeek Chat API

## 验证及边界

在 macOS 26.6.1、腾讯会议 3.48.1 上，用 DeepSeek Flash 的 Responses 后端连续操作两份新草稿。每次从默认 30 分钟开始，先开启成员入会静音，再设置 1 小时。两次均由一次 app.delegate() 完成。测试独立读取表单后关闭草稿。SDK 来自 fcd294b9 上的当前工作树，实测签名驱动的 SHA-256 为 e79a6b75c9dcce0db8c09993e8515efaaad90d2944bf43f629119a0016dff68f。两次验收的逐项核对

原实现用整次委托开始后的 1 秒分配写后等待，且用整张候选列表判断能否再点。滚动带来的候选变化既可能放过第二次点击，也可能让延迟出现的菜单触发过早交回。现在每个委托写操作从本次开始计算可选观察时间，同时受委托原有截止时间和取消通道约束。连续选择同一按钮的快捷入口只补一次窗口观察。菜单选项进入候选后可以继续选择，读回仍无变化时保留回执并交回。界面已经变化时，模型可以通过显式操作再次按同一按钮。单选与复选的候选也显示采集到的勾选状态。Harness 实现 · 回归用例

原件 `cua-docs:decisions/api-and-replay.md`。 内容摘要 `cc3af8831bfda242`。

[相关 · \[macOS\] 地图同名地点候选倒序后模型改选低信息量结果](../../../issues/2026/11/I_20261126_cua-0029-maps-entity-choice-order-bias.md) · [同月目录](INDEX.md)
