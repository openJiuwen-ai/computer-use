---
topics: ["project-evolution"]
sources: ["cua-docs:ga-implementation-progress.zh-CN.md"]
---

# [macOS] macOS SDK GA 实施记录

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

开始：2026-11-02；最近更新：2026-11-03。当前状态修正：主要实现与已有验收成果保留，但整体 GA 目标尚不能认定完整达成。 用户要求重新对照最初讨论后的完成度复核指出：捕获图像拖拽仍有已知机制资格差异未闭合，本轮原腾讯会议受影响链的组合验收待补齐，另有较小收尾 helper 错误。GA 前腾讯会议三个具体修复的实机证据继续保留，不重列为未修 bug。此前“阶段 0–5 全部完成”的总括结论过强；阶段 4/5 的整体收口需据此补齐。下表及末节保留上一轮关闭时的实现与验收记录，不再作为无未完成项的当前结论。原始通过、失败、版本和授权材料均保留，不改变既往 Goal 状态。

2026-11-03 后续补充：最新DeepAgent 运行复盘已提供当前真实失败证据，包含主界面 NX 接收层的实体指针依赖、窗口实例入口歧义和原图／交付图坐标混用。用户最新决定 D33 为当前给完整输入权限、记录第三档需求与实际影响，权限管理后置；主方案与 AGENTS 已同步，产品代码及运行默认值尚未据此调整。下文默认关闭第三档及授权验收材料保留为历史事实，不作为当前继续建设权限管理的要求。

## 验证及边界

匹配驱动 9d64c377b61d47e9d564d62408677708da680e74cb9b2cb2a1cf8a648fc67b42（build-toggle-captured-point.log）下，以下真实公开 SDK 链已经完成，均 allow_global_input=False：

pointer-buttons-fmv8hhwe：原截图坐标命中同窗 AXGroup，一次调用完成 left/right/middle/double；实际 buttonNumber、clickCount 与成对释放正确。首个 left 从冷窗口开始，SDK 必要时准备原窗口前台；后续例已在前台，不能声称四例分别覆盖冷后台。鼠标、held 状态、剪贴板及 guard 不变。新 foregroundWindowPoint 资格只属于已确证原截图／窗口／点／同窗命中的路线，准备和逐事件阶段持续检查，不放宽未知归属或普通元素路线。

原件 `cua-docs:ga-implementation-progress.zh-CN.md`。 内容摘要 `36996e79fd609753`。

[同月目录](INDEX.md)
