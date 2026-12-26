---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/NATIVE-CLICK-INACTIVE-01-background-first-click.md"]
---

# NATIVE-CLICK-INACTIVE-01 — 明确未激活的应用仍被判为可接收首次定向点击

原始问题快照 `NATIVE-CLICK-INACTIVE-01-background-first-click`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证当前原 API 首效。作者 706bc24e8432cfdfd59a02cf5f4b7e23ec5fa0dc，合入 Root 920e6dd9，签名驱动 0b0848133641d55f01adc7b81bde32975cbe662ecaea6c228301ea6dcb690f3c。

从 DIVERSE04-WRITE-02 的原侧栏 X 单次坐标点击出发，在 worker01 的 Inkscape1.4.4/GTK3.24.51/exclusive、自建独立配置和两文档上得到当前负例：第二文档尚无内容输入，一次 App.click(at=(759,135)) 已派发，立即与延迟 PNG 都仍有 Fill and Stroke，标题无修改标记。原生准备返回后 applicationActive=no/systemForeground=false，但缓存只记通知与窗口选择已返回；请求 down 期间宿主转到前台，控件未关闭。


来源 `cua_issues:historical/source-records/cua-dataset/NATIVE-CLICK-INACTIVE-01-background-first-click.md`。

[同月目录](INDEX.md)
