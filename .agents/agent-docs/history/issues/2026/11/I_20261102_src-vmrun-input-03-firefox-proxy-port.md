---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-INPUT-03-firefox-proxy-port.md"]
---

# VMRUN-INPUT-03：Firefox代理端口输入无确认路线

原始问题快照 `VMRUN-INPUT-03-firefox-proxy-port`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已修复并通过当前原 Element API 首效验证；候选 1f275e8b（基 Root a86），待集成。仅规范整数值替换范围，历史失败证据保留，priority=null。

原D01-049 retry01，566/exclusive/full0/1；手动代理模式与HTTP127.0.0.1已确认。对已观察端口stepper typeText(9999,replace=True)返回No confirmed route can perform this intent in current desktop mode、effectpossible。只读后仍0且报告焦点；不重放，取消未保存配置后NoProxy/HTTP空/port0确认。未保存Manual，不把安全取消算完成原设置→保存→恢复业务。


## 定位或复核

原字段的AXValue为CFNumber、Min/Max为0/65535，AXValueDescription为规范字符串0；AXSelectedText/Range缺失且SelectedText setter不可用。原生whole-value producer此前只覆盖文本框/组合框；把这个数值控件聚焦不能创造文本选区/编辑协议。修复在所属原生值替换资格和payload分支，增加显式integerValueReplacement合同，公共API与统一写主干/Gate/预算/lease/派发进度未变。

新合同只支持原enabled AXIncrementor、普通已知subrole、非readonly、可写AXValue、明确不可用的selected-text setter、有限且精确可表示的整数current/min/max、与当前整数一致的canonical AXValueDescription；请求也必须为范围内规范整数字面文本。前导零、-0、空白、小数/指数/locale格式、bool/NaN/不安全精度、缺失/冲突范围或显示、readonly/unknown能力不使用该新路线。不新增insert/paste/键盘选区或commit含义。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-INPUT-03-firefox-proxy-port.md`。

[同月目录](INDEX.md)
