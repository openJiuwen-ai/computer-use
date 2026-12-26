// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

function roundText(round?: Round) {
  if (!round) return "";
  return [
    round.summary,
    round.output,
    ...Array.from(round.calls.values()).flatMap((call) => [call.id, call.name, call.args, call.result]),
  ]
    .filter((v) => v !== undefined && v !== "")
    .join("\n");
}
function roundView(task?: PanelTask) {
  const round = task?.selected;
  if (!task || !round) return note("暂无推理记录");
  const index = task.rounds.indexOf(round);
  const nav = `<div class="row turnNav">${button("earlier", symbolPath("left", 13), "上一轮", "", index === 0)}
    <span class="which">第 ${index + 1} / ${task.rounds.length} 轮</span>
    ${button("later", symbolPath("right", 13), "下一轮", "", index === task.rounds.length - 1)}${gap}
    <span class="mono muted">${round.at.toFixed(2)}s</span>${divider}<span class="muted">${round.calls.size} 次调用</span></div>`;
  const section = (title: string, body: string, style = "") =>
    `<div class="origin">${title}</div><pre class="orig ${style}">${escapeText(body)}</pre>`;
  let body = "";
  if (round.summary) body += section("推理摘要原文", round.summary, "agent");
  if (round.output) body += section("Agent 输出", round.output, "agent");
  for (const [index, call] of Array.from(round.calls.values()).entries()) {
    if (index) body += '<div class="splitter"></div>';
    const state = call.state || (task.running ? "等待返回" : "未收到回执");
    body += section(
      `<span class="mono muted">#${escapeText(call.id)}</span><span class="mono accent-ink">${escapeText(call.name)}</span>${gap}<span>${state}</span>`,
      call.args ?? "—",
    );
    if (call.result !== undefined) body += section("工具返回", call.result);
  }
  return `${nav}<div class="originals">${body || note("暂无输出")}</div>`;
}
function eventView(task?: PanelTask) {
  if (!task) return note("暂无任务事件");
  const rows = task.events.map(
    (event) => `<div class="log muted"><span class="mono">${event.at.toFixed(2)}s</span>
    <span class="point"></span><code>${escapeText(event.name)}</code><span class="last">${escapeText(event.detail)}</span></div>`,
  );
  return `<div class="timeline">${rows.join("")}</div>`;
}
function sessionView(task?: PanelTask) {
  return (
    pair("模型", settings.current.model || "—", "mono") +
    pair("协议", settings.current.protocol || "—", "mono") +
    pair("会话", settings.conversation || "—", "mono") +
    pair("全局键鼠", settings.globalInput === true ? "已开启" : settings.globalInput === false ? "已关闭" : "—") +
    pair("结束状态", task?.phase || "—")
  );
}
function debugView() {
  const labels = ["逐轮原文", "事件", bridge.voice ? "音视频" : "画面", "会话"];
  const tabs = labels.map((name, j) => button("tab-" + j, name, name, ui.tab === j ? "active" : "")).join("");
  const task = visibleTask();
  let content = "";
  switch (ui.tab) {
    case 0:
      content = roundView(task);
      break;
    case 1:
      content = eventView(task);
      break;
    case 2:
      content = pair("最近画面", pictureStatus());
      if (task?.reason) content += pair("采集异常", task.reason, "warn");
      if (bridge.voice) content += pair("音频", audioStatus()) + pair("语音提交", "停顿约 1.2 秒自动发送");
      break;
    case 3:
      content = sessionView(task);
      break;
  }
  const metric = (name: string, value: string, unit = "") =>
    `<span>${name} <strong class="mono">${value}</strong> ${unit}</span>`;
  return `<aside class="debug"><div class="tabs row">${tabs}${gap}${icon("copyLog", "copy", ui.tab === 0 ? "复制本轮原文" : "复制当前调试信息")}</div>
    <div id="details">${content}<div class="metrics">${metric("工具", valueOfMetric(task?.count), "次")}${divider}
      ${metric("纠偏", valueOfMetric(task?.corrections), "次")}${divider}${metric("Token", valueOfMetric(task?.tokens))}${divider}
      ${metric("耗时", "<span data-duration>—</span>")}</div></div></aside>`;
}
