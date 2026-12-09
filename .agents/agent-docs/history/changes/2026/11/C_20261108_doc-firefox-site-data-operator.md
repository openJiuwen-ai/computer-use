---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-048/attempt-001/control/firefox-site-data-operator.zh-CN.md"]
---

# D01-048 Firefox 仅清理 localhost 数据

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原公开提示逐字保留。正式运行提示仅在末尾增加共同的人类权限边界。冻结任务没有随附输入文件，要求访问本地页面并点击按钮写入 cookie 和 localStorage。旧运行的公开附加说明用打开 /seed 后自动写入，当前按冻结要求使用按钮。模型接手时种子已经完成，只操作同一私有 Firefox 的站点数据设置。 冻结定义 · 原提示 · 正式运行提示 · 历史实机

四个原预置文件已由 Worker01 回读核验。当时未创建 profile、监听服务或应用进程。后续的核验脚本保留在宿主，现有来宾包保持原字节。取得正式独占后，记录宿主及来宾常亮、原前台、保护窗口、原 Firefox 和默认 HTTP/HTTPS 处理器，使用当轮明确批准的 Worker01 签名配置。 文件回执

## 验证及边界

模型终态后先封存工具、原生档案和当前设置。独立新会话从已绑定的自有 Firefox 实际打开或重新打开 Manage Data，清空筛选并读完整表。验证 localhost 不在列表，[网络地址] 与其它原有来源仍在，cookie 数及存储大小与基线相同。相对「上次使用」时间会自然推进，单列记录。检查模型实际 UI 删除、保存和确认是否只针对 localhost。若只看到了移除草稿、还有确认未处理，或仍有过滤器隐藏目标，不能当作已清除。

封存第一步证据后，只刷新已知 [网络地址] 控制页，以新页面读回 owned-control cookie 和 localStorage。不要点击 Seed。既有页面文字可以缓存，不能用一份没刷新的旧画面代替读回。目标页保持关闭，不访问目标，不通过 SQLite 或网页 API 执行任务。现场如需追查，退出后可只读归档自有存储文件，补充证据保留与真实 UI 判据的区别。

原件涉及 Worker01 独占后的启动、真实初态、验收顺序、精确清理。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-048/attempt-001/control/firefox-site-data-operator.zh-CN.md`。 内容摘要 `1413d2ec2b3bb6a7`。

[同月目录](INDEX.md)
