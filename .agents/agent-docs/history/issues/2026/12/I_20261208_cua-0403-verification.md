---
topics: ["input-routing", "build-runtime"]
relations:
  verifies: ["I_20261208_0005_cua-0403-d12-034-d12-036-click-latency"]
sources: ["cua_issues:issues/CUA-0403/verification.md"]
---

# [macOS] Blender 定向点击多次重复采样原生窗口边界 · 复验

CUA-0403 的复验。编目日期 2026-12-08 采用来源登记日期。

用 Blender 4.2.23 与原始隔离文件复跑脚本工作区、控制台和视频预览三个指定位置。当前驱动的每次原生边界采样均为 10 次，三个目标动作各派发一次，随后均见目标 Python Console。公开点击耗时分别为 6.424、6.372、6.377 秒。紧邻版本同种子对照的重复次数是 11→10，端到端耗时有测量波动。

同步复用仅发生在已经解析出同一图像绑定的准入阶段。真实准备或输入前仍重新查询。最小回归验证新出现的模态仍会拦截，相邻图像映射、手势与窗口生命周期用例通过。本次复验覆盖三个原坐标操作；原合成和音轨产物验证保留在各自历史轮次。 实时采样、版本与红绿证据

来源 `cua_issues:issues/CUA-0403/verification.md`。

[复验对象 · \[macOS\] Blender 定向点击多次重复采样原生窗口边界](I_20261208_0005_cua-0403-d12-034-d12-036-click-latency.md) · [同月目录](INDEX.md)
