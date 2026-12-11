---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-events-2026-10-16.zh-CN.md", "document-revision:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] Windows 讲述人静态逆向：事件、缓存与 Remote Operations

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16。研究对象为本机 SRH.dll 10.0.26100.9549，SHA-256 d3bdc585d2a35812684bed49b27d897600d6ea1ff4fa8f8a5a54afee6164d86b，x64 首选映像基址 0x180000000。下文地址均为 RVA，加该基址可得到本次分析 VA。

已确认的关键机制包括：事件分组注册、焦点 callback 的异步转交和条件性复核、Notification 的局部回读，以及 Remote Operations 结果处理中与开源参考版本不同的分支。

## 机制与选择

REA 00012 确认焦点 callback 调用 0x2ab47c 并检查其真假值。该函数及双元素入口 0x2ab3bc 在辅助解码中都会创建新的 UiaOperationScope 并包装给定 UIA 元素，有 true／false 两个出口；本次未对它们补做 REA 异常处理／funclet 的完整复核。结合公共符号名与固定开源库模型，将其解释为元素进入 remote 上下文的能力探测属于静态推断。不能把 true 当作后续全部 opcode、全部提供方调用或业务效果都受支持。

本次没有恢复讲述人所有业务调用的逐 opcode 预检，也没有确认统一的全局 fallback 策略。开源 abstraction 有 IsOpcodeSupported 及 local／remote 两套分派，但这些公开源码能力不能自动转写为本 DLL 所有调用者都会使用它们。公共 Core API 同样把 opcode 支持查询作为单独接口提供。CoreAutomationRemoteOperation

## 验证及边界

原始材料位于本地忽略目录 .artifacts/rea-narrator-20261016/events/，其中 README.md 列出脚本、命令和完整文件用途。

实际 REA 6.5.0 inspect-artifact Evidence · 目标文件哈希、尺寸、PE 分类；Evidence ID ev_c78d42d1333e161d2983cfb45851c3b71e48349b8cf6701f83129c66ae54b809 · 该 inventory 本身不是反编译

原件 `cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-events-2026-10-16.zh-CN.md`。 版本 `9133f9270670e86e7d4e5df0f69547b68e7c81c8`。 内容摘要 `85af527931ed8679`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9133f9270670e86e7d4e5df0f69547b68e7c81c8/docs/research/observation/windows-narrator-reverse-events-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
