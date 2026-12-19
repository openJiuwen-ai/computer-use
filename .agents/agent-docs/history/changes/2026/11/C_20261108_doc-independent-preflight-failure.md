---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/worker01-controlled-ab-002-guest/independent-preflight-failure.zh-CN.md"]
---

# AB002 基线测量前失败

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 打开了本轮自有的 Wireshark FTP 初态。MCP runtime 自检通过，外部 relay 启动了 SHA e4618e52041ea1b4bd004b5e8a33c2a1326499ece7aa4ab2f9ab9a492f18ab23 的真实驱动。原生请求 0–9 的转发哈希全部一致。公开结果已有确切文件路径、FTP 行和 OWNED_APP 0 0，随后结束于 AssertionError。没有原生写入、采图、控制帧或候选测量。公开输出 协议哈希 运行日志

仓外测量脚本生成的第 14 行误把数值型公开应用别名 r.app_id=0 和原生目录 application='instance:8C75D766-967D-4B8E-8E39-75BD4DB0DE36:0' 直接比较。修正后的 arm 使用已确认目录中的原生 app selector 和会话，并从相同 InstanceState 解析公开窗号，验证精确主窗。用实际 AB002 req5 和公开别名复演，旧探针仍在第 14 行失败，新探针按原顺序打开、写 arm、显式读取。新版 9 项离线测试通过。AB002 不计真实交付对照。修正后脚本 红例 绿例 AB003 密封清单

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/worker01-controlled-ab-002-guest/independent-preflight-failure.zh-CN.md`。 内容摘要 `83a79b35285b5545`。

[同月目录](INDEX.md)
