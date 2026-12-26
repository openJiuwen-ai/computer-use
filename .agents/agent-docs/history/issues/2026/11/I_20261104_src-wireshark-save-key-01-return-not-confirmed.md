---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/WIRESHARK-SAVE-KEY-01-return-not-confirmed.md"]
---

# WIRESHARK-SAVE-KEY-01：保存面板回车后仍需点击 Save

原始问题快照 `WIRESHARK-SAVE-KEY-01-return-not-confirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

旧Name替换41对键及Return一对完整process，后台面板仍在；当前同宏AXValue替换后定向Return首次保存正确14包文件，旧替换与新路线不同。


## 定位或复核

状态：当前原后台 API 首效已验证（现有原生值替换路线覆盖），priority=null。历史首次 Return 未消费的确切系统原因未确证，不改写旧失败。

D13-058 的013 Return后保存对话框仍在，014观察后015点击可见Save完成。原报告与小client记录保留了这个过程，不能因最终TCP流任务通过而当作按键首效没有问题；也不能仅凭面板仍在断言按键被项目漏发。


来源 `cua_issues:historical/source-records/cua-dataset/WIRESHARK-SAVE-KEY-01-return-not-confirmed.md`。

[同月目录](INDEX.md)
