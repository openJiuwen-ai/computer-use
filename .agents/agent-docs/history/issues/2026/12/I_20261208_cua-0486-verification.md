---
topics: ["project-evolution"]
relations:
  verifies: ["I_20261208_cua-0486"]
sources: ["cua_issues:issues/CUA-0486/verification.md"]
---

# [macOS] 资料保存已派发却留在编辑页，清除原有头像后可保存同一简介 · 复验

CUA-0486 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，在正式批次 os-omni-macos-2026-12-03 的 #36 同初态中重现。通过 UI 修改 Bio 并点击 Save profile 一次。服务只读状态已为 Community lead，原头像散列相同，profile_updated 事件数仍为零，表单保留。取消该编辑视图并重开资料页，可以正常读到新简介。

客体原版 public/app.js 的 profile-form 提交同时发送 displayName、bio 和原头像。服务端 server.js 的 PATCH /api/profile 在 634–657 行先写入简介，再校验头像。预置头像为 /assets/…，校验只接受空串或特定图像 data URI，故返回 INVALID_AVATAR，成功事件与前端刷新均被跳过。改头像会损失已有数据。原 #37 后来主动提交了另一个简介的单独决策仍按原记录解释。

保存前后、头像散列、事件与重新进入页面

来源 `cua_issues:issues/CUA-0486/verification.md`。

[复验对象 · \[macOS\] 资料保存已派发却留在编辑页，清除原有头像后可保存同一简介](I_20261208_cua-0486.md) · [同月目录](INDEX.md)
