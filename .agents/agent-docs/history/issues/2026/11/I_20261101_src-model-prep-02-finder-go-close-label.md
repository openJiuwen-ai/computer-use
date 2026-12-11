---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-PREP-02-finder-go-close-label.md"]
---

# MODEL-PREP-02：把Finder输入行Close按钮当成取消对话框

原始问题快照 `MODEL-PREP-02-finder-go-close-label`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

状态：模型语义误判与准备编排限制已识别；原生标签有歧义，未证项目错误派发或丢失父链。后续正常Escape导航待验。

Finder02的旧Go面板原AX节点t7是AXButton，Description=Close、Identifier=CloseButton、AXParent直接为sheet；项目忠实显示为sheet直属button Close。它的(975,289,18,18)bounds对应截图输入行右端圆×。唯一AXPress投向原t7、status0、cleanup complete；随后路径变空，原sheet仍开。只可确认按钮清空内容，不能以名称和派发回执认定对话框关闭。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-PREP-02-finder-go-close-label.md`。

[同月目录](INDEX.md)
