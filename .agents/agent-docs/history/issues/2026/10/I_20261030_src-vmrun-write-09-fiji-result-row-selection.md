---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-09-fiji-result-row-selection.md"]
---

# VMRUN-WRITE-09：Fiji 结果下拉行点击只确认 AX 选择，图像未切换

原始问题快照 `VMRUN-WRITE-09-fiji-result-row-selection`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：已评估遗留（类别2，限已核安装版本与结果选择器，未修复）；原 Desktop 坐标选择补救已验证。D16-042 业务通过不消除原元素首效问题。

Root已查看041原PNG和最终scatter-desktop.png，逐行核039输入审计；原日志128026683B、SHA aa510d3f923ee9254203e7009789f7e7cc2fc26ae1ad742257ef91b1d7c1b34f。尚未知是Java选择动作与鼠标激活的语义差异、应用处理、绘制更新或其他因素。与Slicer popup或Krita工具案只比较现象，不自动合并根因或套用适配。后续先审真实role/action/owner图与官方provider实现，再决定安全通用修复或有界复验；不得在效果未知后自动补发。


## 定位或复核

root 已集成 f7f326be：只在显式请求时查询 AXSelectedChildren/AXSelectedRows 是否可写，默认采集不扩张，不新增 writer/选择动作。真实 native IsAttributeSettable→wire→Python 生产路径回归保留 true、false 与原始错误 unknown；能力声明不能证明 Combo 提交或 ItemEvent。

只读作业 FIJI-READONLY-CAPABILITIES-01 已批准给修复侧，使用 f7f/driver8583/manifest1751 精确包。当前原结果 Combo C 为必需，其余已观察的父菜单/列表/行可缺，缺失记 unknown；最多一次 helper、六个显式能力 leaf，并只读查询实际 receiver。禁止选择、按键、点击、激活及重建场景；只读回执不作原 WRITE09 行为验收。状态：待解决，提交机制仍待取证。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-09-fiji-result-row-selection.md`。

[同月目录](INDEX.md)
