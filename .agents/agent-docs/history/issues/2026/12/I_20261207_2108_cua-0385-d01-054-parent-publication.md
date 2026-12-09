---
topics: ["target-binding", "build-runtime"]
sources: ["cua_issues:issues/CUA-0385/issue.md"]
---

# [macOS] Chrome 主树授权按钮被绑定到父窗口而非确认的权限弹窗

原问题号 `CUA-0385`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D01-054。

## 现象与触发条件

从主网页树找到可操作的权限弹窗拒绝按钮并点击。展示引用应保持原元素并指向已确认的实际子窗口。

修正文档约束后，父范围的 Element.click 仍以目标移出原表面为由零派发。同一 AX 按钮在独立确认的弹窗子树也可见。

attempt-005 归档结果效果待确认，入口 public_sdk_scripted，驱动 SHA-256 d7b8f77df05698af296e8ecfd47b1af78c0902ddd5006bb7a20e5c3fc651ddb4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目观察。主树展示沿用父窗口作为输入表面，丢失了已证实的宿主与原生子窗口关系。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0385/issue.md`。

[同月目录](INDEX.md)
