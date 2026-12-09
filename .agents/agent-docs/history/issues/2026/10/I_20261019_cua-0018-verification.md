---
topics: ["window-observation", "performance"]
relations:
  verifies: ["I_20261019_cua-0018"]
sources: ["cua_issues:windows/issues/CUA-0018/verification.md"]
---

# [Windows] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根 · 复验

CUA-0018 的复验。编目日期 2026-10-19 采用来源登记日期。

执行者：用户授权自行验收的同一会话。候选 C11-directory-process-isolation-20261019，274个核心文件及6个附加文件固定；Windows 驱动 SHA-256 为 7c325ff2deca5be27145521d5da6af7fdf9c21edcb2f39846494f9c206f08cf3。通过源码 SDK／标准 MCP 客户端运行，没有更新插件或重启 Codex。实机、边界及全量回归已通过，本项 closed / fixed；整体仍未达到 GA。

原 C10 最小故障 · 不相关窗口的 UIA 目录属性延迟五秒，applications 后同 lease 的健康目标 node=null；独立只读根探针48ms内读到同一目标完整文字，确认连带降级机制

C11 shared 原生三轮 · 每轮新夹具和驱动；目录约1.750／1.703／1.719秒后目标有根；慢调用仍进行时读到完整值；结束目录 lease 后原根仍可用；公开 SDK 实际替换中文／emoji并回读；独立夹具状态、Guard field和前台均正确；实际98模块及显式驱动路径／哈希符合冻结清单

来源 `cua_issues:windows/issues/CUA-0018/verification.md`。

[复验对象 · \[Windows\] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根](I_20261019_cua-0018.md) · [同月目录](INDEX.md)
