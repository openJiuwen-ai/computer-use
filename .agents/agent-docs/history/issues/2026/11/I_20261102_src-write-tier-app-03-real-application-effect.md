---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-TIER-APP-03-real-application-effect.md"]
---

# WRITE-TIER-APP-03：Code新文本菜单未确认原窗口编辑器

原始问题快照 `WRITE-TIER-APP-03-real-application-effect`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

复用原3／6／8观察：每次36个File菜单项中23项 AXIdentifier 同为 itemSelected:，没有可验证的唯一命令身份。前台／后台／再前台的New Text File绑定不同，不能以名称、位置或Cmd+N改绑。精确Electron43.7.7源码将setMainMenu排到NSDefaultRunLoopMode，遂实现并机制测试“先保留原菜单tracking，再合法前台准备，再原叶项”的通用顺序候选3a9a21ac；严格process/window/path/membership与可见popup校验保持。

一次新隔离实机的背景fresh菜单点击在原popup校验停止：AXPress父菜单并未建立可确认的可见tracking surface；requested posts 0、无foreground准备、cleanup complete，Code仍Welcome、Calculator仍前台。候选已拒绝并撤离活动修复树，只保留调查分支，不合入。依据有限评估与审计按第二类遗留保留；现有前台重新观察有效新菜单的路线已由原16f5真实验证。没有放松membership或发送旧叶项，不继续微探针。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-TIER-APP-03-real-application-effect.md`。

[同月目录](INDEX.md)
