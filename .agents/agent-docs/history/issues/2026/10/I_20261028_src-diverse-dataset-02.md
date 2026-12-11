---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-DATASET-02.md"]
---

# DIVERSE-DATASET-02

原始问题快照 `DIVERSE-DATASET-02`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已评估遗留（应用扩展／任务兼容限制，已有 Text and Font 绕过）。D11-014 任务期望字体替换对话框定位缺失字体对象；Inkscape 1.4.4 本次启动/重开没有弹替换框，点击缺失字体警告无可见变化，Text 菜单提供 Text and Font 面板，面板列缺失 family（划线）并可选 Arial 替换。未证明整个应用不存在替换对话框，原对话框定位 criterion 未确认。证据见本次 execution-current 与原 MCP 日志；评估版本及合同差异。

状态：已确认扩展扫描只读inline style的实现限制；GUI同项列字体对照已确认双方相同失败；Find/Replace仅项目实测无匹配。不归SDK输入绑定，原任务缺失字体对话框可用性问题仍单独待确认。


## 定位或复核

项目首次元素点击已打开专用扩展，List all fonts / Entire drawing 一次Apply返回无字体；明确输入NonExistentFont→Arial的独立一次Find/Replace返回无匹配。Root实际审阅了参数页及两次输出PNG，未以dispatched代替效果。独立Terra/Codex在唯一名称、原seed字节相同副本上执行同项List all fonts / Entire drawing，一次Apply返回相同无字体消息。Codex替换分支未做，不能宣称该分支双方都已测试。

扩展源码与两套GUI结果支持应用扩展的presentation属性兼容缺口。任务要求‘列出缺失字体及使用它的文本对象’未满足，正式任务记fail；原Text and Font已验证的Arial替换、保存/重开另作为绕过保留，并不清除专用列表失败。项目该次AX完整文档URL及扩展归属未提供，两同名owned文稿的精确绑定限制保留，未将未知伪造确定。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-DATASET-02.md`。

[同月目录](INDEX.md)
