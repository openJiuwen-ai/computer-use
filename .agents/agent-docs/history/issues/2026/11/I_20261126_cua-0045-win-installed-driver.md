---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:windows/issues/CUA-0045/issue.md"]
---

# [Windows] 安装版 Windows 驱动复制到缓存后无法启动

原问题号 `CUA-0045`。按原卡登记日，首次发生时间未单独标明编入 2026-11-26。

## 现象与触发条件

Windows 冻结应用和已安装 wheel 无法借用已有同置驱动；深缓存会超出路径约束。


## 原记录的归因与证据

驱动定位默认把资源物化至用户缓存，安装打包和签名又有不同的路径与完整性合同。


## 证据范围

其他分发形态以及具体现场范围按发布验收。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:windows/issues/CUA-0045/issue.md`。

[同月目录](INDEX.md)
