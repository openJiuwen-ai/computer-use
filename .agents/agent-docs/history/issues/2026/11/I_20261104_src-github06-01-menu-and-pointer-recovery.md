---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/GITHUB06-01-menu-and-pointer-recovery.md"]
---

# GITHUB06-01: GitHub Desktop 菜单和文件行输入的观察问题

原始问题快照 `GITHUB06-01-menu-and-pointer-recovery`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

Show in Finder叶AXPress未调用，准备影响造成possible且后续绑定变更；close/read及tree/image差异是跨时采样。文件行坐标错菜单与176同源，双屏准备失败另属环境。


## 定位或复核

状态：待调查。2026-10-29，D13-032，exclusive 冻结驱动 ecc378e9d7acd149c322f6a281617cf590fbb48f80ee5a8cbd53db7533489df5。

读取 Repository 菜单后点击 Show in Finder 元素 235，返回“selected item is no longer confirmed within the observed application menu”，effect possible；后续观察 GitHub Desktop，listApps 未见 sample-repo Finder 窗口。未立即重放。完成丢弃后从新界面 Show in Finder 按钮成功打开对应 Finder 窗口。


来源 `cua_issues:historical/source-records/cua-dataset/GITHUB06-01-menu-and-pointer-recovery.md`。

[同月目录](INDEX.md)
