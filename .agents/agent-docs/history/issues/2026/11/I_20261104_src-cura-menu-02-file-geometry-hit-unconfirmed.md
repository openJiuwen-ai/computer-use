---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-MENU-02-file-geometry-hit-unconfirmed.md"]
---

# CURA-MENU-02：窗口内 File 菜单元素的命中几何未确认

原始问题快照 `CURA-MENU-02-file-geometry-hit-unconfirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：跨层兼容；归因证据：已确认。

同原File中心及候选点在后台/前台、应用/system-wide AX均命中disabled sibling或窗口而非目标；同点坐标点击真实展开File，排除纯搜索超时和仅需激活。


## 定位或复核

状态：已确认当前原生命中信息缺口；元素拒绝符合现行身份边界，原 Element 首效未修复；截图坐标路线已实机验证。未修改生产代码，priority=null，不擅自放宽为粗略边缘或 sibling 点击。

2026-11-02 在 worker01、exclusive、Python cbbbb＋CURA-MENU-01 候选 driver9eb83534 中，Preferences→Configure→关闭设置的元素操作链已经首次生效。再次读取原主窗口后，对已观察的 2 menu bar &File 执行一次 click()，返回 No click delivery ... element's center is not confirmed as this native hit target、effect none，后续只读仍为普通主界面，未展开 File 菜单。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-MENU-02-file-geometry-hit-unconfirmed.md`。

[同月目录](INDEX.md)
