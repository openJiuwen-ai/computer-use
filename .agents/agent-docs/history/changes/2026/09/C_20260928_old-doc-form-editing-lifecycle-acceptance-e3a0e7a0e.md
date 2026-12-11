---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/form-editing-lifecycle-acceptance.zh-CN.md", "document-revision:cfc8c6aba90991281a94a0f210723bdb868b5a5f"]
---

# 表单编辑生命周期与保存验收

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

日期：2026-09-28。跨应用测试在 Contacts 新建卡片时发现：AX 回读与 verified 回执均显示文字正确，但点击 Done 后，原来未聚焦字段的姓名、公司与邮箱丢失。这是工具的真实语义缺陷，不能用提示词要求模型逐字段点击来掩盖。

AXValue 可写说明控件接受属性写入，不代表应用的绑定模型、编辑代理或保存流程已收到编辑事件。普通 AppKit NSTextField 加 Cocoa value binding 即可复现：两个字段都显示新值，Save 独立写出的数据模型仍包含第二个字段的旧值。夹具没有覆盖 AX 方法，也没有识别业务软件。

## 机制与选择

旧的优先原生替换路线绕过了编辑生命周期。只增加回读校验无法发现它，因为显示值本身就是对的。

## 验证及边界

修复前原生夹具：两个显示值均正确，保存模型的 second 仍为 old second，明确失败。

修复后原生夹具：严格 shared 和已授权临时前台辅助分别通过；两个模型字段及显示值精确一致，包含中文与 emoji，Save 恰好一次。严格 shared 的 126 个样本、最大间隔 67 ms，四类桌面状态均未观察到变化；辅助模式的 149 个样本、最大间隔 61 ms，首尾恢复，中途有授权的前台和指针变化。

原件 `cua-programmatic-toolkit:docs/form-editing-lifecycle-acceptance.zh-CN.md`。 版本 `cfc8c6aba90991281a94a0f210723bdb868b5a5f`。 内容摘要 `9b7716471aac8474`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/cfc8c6aba90991281a94a0f210723bdb868b5a5f/docs/form-editing-lifecycle-acceptance.zh-CN.md)

[同月目录](INDEX.md)
