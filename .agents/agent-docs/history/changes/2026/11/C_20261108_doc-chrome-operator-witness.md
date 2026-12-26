---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-056/attempt-001/control/chrome-operator-witness.zh-CN.md"]
---

# D01-056 · 精确站点数据证据

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

冻结定义 SHA-256 39c7e3fcbace4f9a5d4b75380ddd510e636281b2afeb43240ad62fff3db5ef14。原提示保留。历史实际准备的 238 字节 site-data.html 摘要为 854814d1adb0a30cb329dbfa9d1989057e7fca86ca9aa8d43cdbcd4bb845a6c5。正常浏览器仅在初始化时从 和 各访问一次。页面写入各自的 host-only 会话 cookie cua_site_data_fixture=1（Path=/，SameSite=Lax）和同名 localStorage 字符串 "1"。

保留同一 owned Chrome 进程的数据目录、原生窗口、调试端口监听身份和原有 Chrome 独立进程的证据。使用每个 origin 上的非写入 / 页做只读 CDP 核对。清理后不再打开会写入的 /site-data.html。CDP 证据仅由操作员读取。模型只通过公共 SDK/MCP 在 All sites 界面完成清理。

## 验证及边界

验证器接受本轮记录，不连接 Chrome 或客体。CDP JSON 的 origins 对象分别以两个完整 origin 为键，每项有当前非写入 url、origin、筛选为精确 fixture 名称的 cookies 列表及 localStorage 字符串／null。CDP 可用查询见官方协议。 DOMStorage 查询 · Cookie 查询

输出只列原始事实、证据摘要、候选原生派发和可复核判据。目标弹窗和其选择路径仍须独立核对，再由调度方评分和归还。

原件涉及 两条判据分别核对、宿主验证。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-056/attempt-001/control/chrome-operator-witness.zh-CN.md`。 内容摘要 `7040f50ff2ad1962`。

[同月目录](INDEX.md)
