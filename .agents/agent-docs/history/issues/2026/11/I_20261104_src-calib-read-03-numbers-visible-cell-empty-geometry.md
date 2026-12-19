---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-READ-03-numbers-visible-cell-empty-geometry.md"]
---

# CALIB-READ-03 Numbers 可见单元格引用缺少实际几何与原生父窗

原始问题快照 `CALIB-READ-03-numbers-visible-cell-empty-geometry`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

冻结包 [本机路径]，driver SHA dfe13a9db09885c1e3b0729309b694943cdf4a8209b818099f95da31b9d5db62。这是综合当前Python IR/MCP修复行为与native QUERY诊断的取证包，不是GA候选；不原地修改8b8619/713c/pointer v2已封包。

实际AXIdentity.read返回invalid时，将原调用stage（属性目录或multiple batch）、overall status、原每field AXValue错误/类型/Role写入日志，然后仅对同原句柄一次core Role/Parent/Window直接QUERY及frontmostPID。原decode/registry失效/安全prefix break/输入规则均不变。只有flag开启时查询，受原read budget/取消检查和0.35秒诊断上限约束；未知/超限保留，不增加激活。


## 定位或复核

root核对：85459尝试frontmostPID仍75060(Code)，前台条件未达成，不能当负例。后续FinderOpen日志 2026-10-28T13-40-18-248Z-54db85ee-8f4f-445c-9768-458f16223d09 L2720起frontmostPID=23293（Numbers目标），Desktop亦Foreground Numbers，但attributeNames及直接Role/Parent/Window仍-25202，构成有效前台负例。

批次 runs/2026-10-28-readonly-identity-ir-verify-01，原MCP84247；native journal 2026-10-28T12-56-53-891Z-540c87c2-209a-4a47-9bad-bd843220b00e.jsonl。dfe diagnostic包 DIAG1，仅原row2（index1/ref7）一次 row.read()。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-READ-03-numbers-visible-cell-empty-geometry.md`。

[同月目录](INDEX.md)
