---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/ZOTERO-SELECTION-KEY-01-element-shift-down-second-refusal.md"]
---

# ZOTERO-SELECTION-KEY-01：元素扩选第二次按键被拒

原始问题快照 `ZOTERO-SELECTION-KEY-01-element-shift-down-second-refusal`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已修复并通过当前原 Element API 首效验证，priority=null。仅键盘扩选范围；原任务过滤合同缺口保持独立。

D03-065 的023先对原行发送一次Shift+Down，第二次仍向原行请求时被receiver-not-ready拒绝；024原图为2项选择，025改用App范围Shift+Down后为3项。后续App成功不能算原Element操作首次成功；也不能在缺少原生焦点链时认定模型选错、项目守卫错误或输入漏发。


## 定位或复核

worker02 精确 Root f4615a4e / c044ca19、Zotero10.0.6，使用独立profile/data和原四条本地RIS正常GUI导入。014一次原 row2.click()→同原row2两次pressKey('shift+Down')：点击和首键派发，第二键的背景及原Gate前台receiver准备均拒绝，第二键请求输入0；015实际图/Batch2确认仅行2、3选中。

根因是键盘接收者准备/校验只承认该行当前拥有焦点，忽略了原行仍在原生选择范围内、焦点沿该范围正常移动的关系。修复提交 ec8c88dd7332c29c20ab76e75b1e4c8e49451442，所属 native keyboard admission/selected dispatch：仅Shift+Up/Down，原AXRow与当前focused AXRow须经有界布局父链属于同一确切table/outline，完整有界AXSelectedRows同时含二者，PID/window/启用及独立键盘焦点关系一致；


来源 `cua_issues:historical/source-records/cua-dataset/ZOTERO-SELECTION-KEY-01-element-shift-down-second-refusal.md`。

[同月目录](INDEX.md)
