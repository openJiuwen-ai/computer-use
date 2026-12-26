---
topics: ["project-evolution"]
sources: ["cua-docs:lcu-source-review-20261105.zh-CN.md"]
---

# LCU 源码阅读与对本项目的启示

研发或验收记录。日期 2026-11-05 采用来源文件或批次日期。

阅读日期：2026-11-05（Asia/Shanghai）。仓库： 。锁定提交：ed1e1cb84d1408b8320ce2b9127b6172d3285650（提交日期 2026-11-02）。本轮为静态源码阅读，未安装 LCU、未运行其测试、未调用其原生服务或操作桌面，也未修改 computer-use 产品源码。仓内 verification 文档中的实机结论是作者的历史证据，不是本轮复现结论。

本地只读检出位于 [本机路径]。主要串读启动与服务派发主链、共享 MCP client、Codex relay、macOS lifetime host 与 Linux translation；安装、平台选择、浏览器、Windows host 提取及测试／文档按依赖抽读。不是逐个测试文件的完整安全审计，也没有读取本机安装包中的闭源核心。

## 机制与选择

macOS 另有并行的宿主生命周期通道：wrapper 将真实 session／turn 通知 private lifetime socket，macos_host.mjs 代为运行原始 SkyComputerUseClient turn-ended；需要时经原客户端发送 IPC turn-ended。它不是重新实现 click 的第二条执行主干。

浏览器走原始 browser provider→官方 Chrome extension／native messaging host，不是 LCU 自己做 DOM／浏览器引擎；当前代码有很窄的 capability 消息变换：agentRequestHeaderEnabled: false 改为 true，其余帧保持透传。这是本地适配策略，应与纯粹字节透传区分。参见 lcu/native_host.mjs。

## 验证及边界

阅读 tests/differential.py、tests/host_delivery.py 和 lifecycle／Linux input／Unicode 相邻测试，能看出它并不只 assert MCP 无异常：

原 runtime 与 LCU 在独立桌面、独立 fixture 上走同一个场景，核对保存文件、真实接收事件、focus／pointer／clipboard 状态。

原件 `cua-docs:lcu-source-review-20261105.zh-CN.md`。 内容摘要 `ea796141d476a1b7`。

[同月目录](INDEX.md)
