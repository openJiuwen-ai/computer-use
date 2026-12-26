---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#13"]
---

# 同一 Inkscape 面板的多张图重复宣称默认坐标

200 项回放的历史复盘。按来源文件或批次日期登记。

同一回包两张图都对同一窗口承诺可输入坐标。

DeepAgent 使用 301e13d9 和签名原生驱动 08a0a47ffdbf63ecffadadf990ab491798fcca7eb7b6786fd362b0840a2a6cb1。e15 请求从截图双击 outputs。SDK 成功解析了一个确切窗口和截图绑定，但选中的像素属于同一结果里较晚的合成图，实际命中坐标在文件选择器左栏。原生随后发起了同进程的前台准备，最终拒绝派发

f458cdb 已合入，真实面板复验只保留正确入口，GTK 精确点未证实有缺陷。

来源 `cua_issues:historical/replay-200-mechanisms.md#13`。

[同月目录](INDEX.md)
