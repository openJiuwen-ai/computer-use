---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-02.md"]
---

# DIVERSE-WRITE-02：Numbers 跨表元素点击未改变选择

原始问题快照 `DIVERSE-WRITE-02`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

跨表E1的AXCell普通click误用AXPress已独立修验；余下AXTable中心命中子Cell，表对象选择与子格选择不同，不能共用Cell修复。


## 定位或复核

WRITE01同表A对照已归因并实施普通AXCell click不隐式AXPress的Python最小例外，待冻结复验；本卡跨表E1仍待B同初态对照，不因共享角色而关闭。AXTable容器case始终独立未知，表中心命中子格不证明表对象选择；NativeRowSelection及AXTable映射没有修改。原坐标invalid、partial、派发unknown及后续模型独立补救证据均保留。测试通过只证明选路/合同，不代替本卡真实效果。

统一candidate已封存（2026-10-28）：workspaces/runtimes/macos-cell-click-menu-candidate-20261028，driver SHA256 753e023abbffa3091dec40755de1d320770db5734ca3f153431df8d98aa5f74f。Native复用本次write03-build已构建签名产物，Native Sources完全一致；相较该构建审计仅Python src/native/semantics.py变更。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-02.md`。

[同月目录](INDEX.md)
