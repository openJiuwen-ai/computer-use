---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/phase2-presentation/separate-details-lifecycle/README-probe.md"]
---

# separate_details 生命周期反事实探针

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

当前状态：收到父任务明确运行信号后已完成一次有界对照，进程退出 0；CPU 探针已停止，没有产品／测试／UI 改动。

probe.py 仅处理已录制的腾讯会议 79／168 节点载荷，不启动 SDK Computer、不联系驱动、不操作桌面。运行前把当前 Python SDK／MCP 源码复制到临时目录并保存 manifest 和归档，同一份源码仅在进程内替换 separate_details 及 formatting 已导入引用：旧函数与末尾返回包裹 try/finally: visit = None 的反事实版本。legacy-details.py.txt 固定旧函数原文。两种函数分别持有自己的递归全局绑定，避免交叉调用。

## 验证及边界

Python 3.12.14。旧函数文件 SHA-256 为 a9a801e7aa996faa5223b12139c43049f7ecf84c0f2b8b37dd45945eea996b29；执行快照中当前产品 details.py 为 e115a05a6a2e003f709f5ea72d43c05b7c2fa2d9093efff5a1667b39dc014739。完整源码 manifest 的规范 JSON 哈希为 9bd2d9fbcbd45f83a765533fb476d4d5279add052a0792da6d07c19db99ddc6d，归档保存在本目录。

所有断言通过，完整结构化产物序列化字节一致：

原件涉及 本次结果。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/phase2-presentation/separate-details-lifecycle/README-probe.md`。 内容摘要 `15ac7e5d01120247`。

[同月目录](INDEX.md)
