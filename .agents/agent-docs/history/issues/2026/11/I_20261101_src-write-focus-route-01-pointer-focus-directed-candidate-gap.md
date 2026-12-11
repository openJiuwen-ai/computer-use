---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-FOCUS-ROUTE-01-pointer-focus-directed-candidate-gap.md"]
---

# WRITE-FOCUS-ROUTE-01：编辑器指针聚焦缺少定向候选

原始问题快照 `WRITE-FOCUS-ROUTE-01-pointer-focus-directed-candidate-gap`。日期 2026-11-01 采用来源标明的日期。

## 来源所载现象

状态：已修复、实际验收并合入稳定分支。

2518044a 的 Audacity Name.focus() 最终成功，原 Name 值 n、选区[1,1)保留。实际先两次AX焦点请求，再以三次全局HID鼠标事件完成聚焦。其 pointer-focus 合同事前正确声明 foreground/globalMouse，公共端选择tier3；不是资源漏报或已证错投。


## 定位或复核

ed85faed 已在组合候选 2cb2c877 中接入固定定向／全局 delivery。作者与独审均完成旧行为红、新行为绿及真实 producer→公共消费者验证。组合后的 NativePointerFocusDelivery 与邻接组、新编译 producer→公共管线检查通过；实机仍需确认原控件是否消费定向点击。

组合源码 2cb2c877 全 SDK 3078 通过、12 跳过；四组原生及架构检查通过；当前源码新编译的 producer→公共管线 25 通过、27 子断言、无跳过。最终签名驱动 4ab0f825、冻结 3264 文件已交付 VM02 A/B/C；此记录不表示应用首效已通过。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-FOCUS-ROUTE-01-pointer-focus-directed-candidate-gap.md`。

[同月目录](INDEX.md)
