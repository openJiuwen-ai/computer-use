---
topics: ["action-receipts", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-WRITE-01-new-project-yes.md"]
---

# CURA-WRITE-01 New Project Yes dispatch versus first observed dialog

原始问题快照 `CURA-WRITE-01-new-project-yes`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

051 Rotate 的 AX 勾选与图中 Move 面板不一致，R键后才见 Rotate；058 Support 的 AX 勾选与顶部 Off不一致，后续坐标关/开及重新切片才见 On。两项保持待归因，不能将本卡 New Project Yes 的原因直接迁移；后续成功不关闭原首效差异。

本轮独立证据审阅。


## 定位或复核

状态：当前原 Yes Element.click 首效已验证覆盖，无新补丁；旧 AXPress/provider 与时序归因继续保留。

D15-055/development-47，Cura5.13/GPT-6.1Terra/27f9/exclusive。010对原公开Yes170调用element.click回dispatched，但同调用后App图仍是New project确认框；011先前真实图坐标(836,429)点击后新图为空平台，Ironing off，完成本任务独立初态。两份原图已由调度者实际查看。保留第一动作已派发、紧随观察仍对话框与后续坐标纠正的先后；现有证据不足区分异步首动作晚生效、捕获时点和原动作无效，不能宣称坐标是必需原因、也不能把后续清空归为原首次已成功。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-WRITE-01-new-project-yes.md`。

[同月目录](INDEX.md)
