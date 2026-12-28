// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

function reasoningLabel(partial: boolean) {
  return partial ? "模型思考（已中断）" : "模型思考";
}
function roundText(round?: Round) {
  if (!round) return "";
  const { reasoning } = round;
  return [
    round.summary,
    reasoning && reasoningLabel(reasoning.partial),
    reasoning?.text,
    reasoning && round.output && "Agent 输出",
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
  const section = (title: string, body: string | undefined, style = "") =>
    `<div class="origin">${title}</div>` +
    (body === undefined ? "" : `<pre class="orig ${style}">${escapeText(body)}</pre>`);
  let body = "";
  if (round.summary) body += section("推理摘要原文", round.summary, "agent");
  if (round.reasoning) {
    const { text, partial, expanded } = round.reasoning;
    const label = reasoningLabel(partial);
    const title = button(
      "reasoning",
      symbolPath(expanded ? "down" : "right", 12) + label,
      (expanded ? "收起" : "展开") + label,
    );
    body += section(title, expanded ? text : undefined, "agent");
  }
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
function relativeTime(seconds: number) {
  if (Math.abs(seconds) < 1) return Math.round(seconds * 1000) + "ms";
  return seconds.toFixed(2) + "s";
}
function eventView(task?: PanelTask) {
  if (!task) return note("暂无任务事件");
  const rows = [...task.events, ...task.speech]
    .sort((a, b) => a.at - b.at)
    .map(
      (event) => `<div class="log muted"><span class="mono">${relativeTime(event.at)}</span>
    <span class="point"></span><code>${escapeText(event.name)}</code><span class="last">${escapeText(event.detail)}</span></div>`,
    );
  return `<div class="timeline">${rows.join("")}</div>`;
}
function stepLabel(call?: ToolCall) {
  if (!call) return "模型请求";
  try {
    const title = asText(JSON.parse(call.args || "{}")?.title).trim();
    if (title) return title;
  } catch {
    // Raw arguments can be incomplete or non-JSON.
  }
  return call.name || "工具调用";
}
function durationLabel(ms: number) {
  if (ms === 0) return "0ms";
  if (ms < 1) return "<1ms";
  return ms < 1000 ? Math.round(ms) + "ms" : (ms / 1000).toFixed(2) + "s";
}
function timingShares(steps: Timing[], nowMs: number) {
  let model = 0;
  let tool = 0;
  for (const step of steps) {
    if (step.interrupted) continue;
    const elapsed = (step.end ?? nowMs) - step.start;
    if (step.call) tool += elapsed;
    else model += elapsed;
  }
  // Split cumulative call time, including both calls when they overlap.
  if (!model && !tool) return { model: "—", tool: "—", modelTime: "—", toolTime: "—" };
  const tenths = Math.round((1000 * model) / (model + tool));
  return {
    model: tenths / 10 + "%",
    tool: (1000 - tenths) / 10 + "%",
    modelTime: durationLabel(model),
    toolTime: durationLabel(tool),
  };
}
function timingDetails(step: Timing) {
  const label = stepLabel(step.call);
  const elapsed = step.end === undefined ? undefined : step.end - step.start;
  const value = elapsed === undefined ? (step.interrupted ? "未完成" : "进行中") : durationLabel(elapsed);
  const bounds = [step.start, step.end].map((ms) => (ms === undefined ? "…" : (ms / 1000).toFixed(3) + "s"));
  const detail = step.call ? ` · ${step.call.name} #${step.call.id}` : "";
  const title = `第 ${step.round} 轮 · ${label}${detail} · ${bounds.join(" – ")} · ${value}`;
  return { label, elapsed, value, title };
}
function speechTitle(point: PanelEventRow) {
  return [point.at.toFixed(3) + "s", point.name, point.detail].filter(Boolean).join(" · ");
}

function timingText(task?: PanelTask) {
  if (!task) return "";
  const rows = task.timings.map((step) => ({ at: step.start, text: timingDetails(step).title }));
  for (const point of task.speech) rows.push({ at: point.at * 1000, text: speechTitle(point) });
  return rows
    .sort((a, b) => a.at - b.at)
    .map((row) => row.text)
    .join("\n");
}

function timingView(task?: PanelTask) {
  if (!task || (!task.timings.length && !task.speech.length)) return note("暂无模型或工具计时记录");
  const steps = task.timings;
  let longest: Timing | undefined;
  let longestMs = -1;
  let axis = 0;
  for (const step of steps) {
    axis = Math.max(axis, step.end ?? step.start);
    if (step.end !== undefined && step.end - step.start > longestMs) {
      longestMs = step.end - step.start;
      longest = step;
    }
  }
  const origin = Math.min(0, ...task.speech.map((point) => point.at * 1000));
  axis = Math.max(axis, ...task.speech.map((point) => point.at * 1000));
  const shares = timingShares(steps, axis);
  axis = Math.max(1, axis);
  const summary = longest
    ? button(
        "round-" + longest.round,
        `<span>最长</span><span class="ellipsis">第 ${longest.round} 轮 · ${escapeText(stepLabel(longest.call))}</span>${gap}
         <strong class="mono">${escapeText(durationLabel(longestMs))}</strong>${symbolPath("right", 12)}`,
        `查看第 ${longest.round} 轮轨迹`,
        "slowest",
      )
    : "";
  const box = `${origin} 0 ${axis - origin} 10`;
  const rows = steps.map((step, index) => {
    const { label, elapsed, value, title } = timingDetails(step);
    const bar = `<svg aria-hidden="true" data-step="${index}" viewBox="${box}" preserveAspectRatio="none">
      <rect x="${step.start}" y="1" width="${elapsed ?? 0}" height="8" vector-effect="non-scaling-stroke"/></svg>`;
    const body = `<span class="mono muted">${step.round}</span><span class="ellipsis">${escapeText(label)}</span>
      ${bar}<span class="mono">${escapeText(value)}</span>`;
    const style = `timingRow${step.call ? " tool" : ""}${step === longest ? " hot" : ""}`;
    const html =
      !step.call && elapsed === undefined
        ? `<div class="${style}" title="${escapeText(title)}">${body}</div>`
        : button("round-" + step.round, body, title + " · 查看轨迹", style);
    return { at: step.start, html };
  });
  for (const point of task.speech) {
    const at = point.at * 1000;
    const label = [point.name, point.detail].filter(Boolean).join(" · ");
    const html = `<div class="timingRow speechPoint" title="${escapeText(speechTitle(point))}">
      <span>语</span><span class="ellipsis">${escapeText(label)}</span>
      <svg aria-hidden="true" viewBox="${box}" preserveAspectRatio="none">
        <line x1="${at}" x2="${at}" y1="0" y2="10" stroke="currentColor" stroke-width="3" vector-effect="non-scaling-stroke"/>
      </svg><span class="mono">${relativeTime(point.at)}</span></div>`;
    rows.push({ at, html });
  }
  rows.sort((a, b) => a.at - b.at);
  const start = origin < 0 ? relativeTime(origin / 1000) : "0s";
  return `${summary}<div class="timingRow scale"><span>轮</span><span>步骤</span>
    <span class="mono" title="任务提交前的听写为负值，语音标记显示相对时刻">${start}<span data-origin="${origin}" data-axis="${axis}">${durationLabel(axis)}</span></span><span>${task.speech.length ? "耗时/时刻" : "耗时"}</span></div>
    <div class="timings">${rows.map((row) => row.html).join("")}</div>
    <div class="timingLegend" title="按模型和工具的累计调用耗时计算，重叠时分别计入，空档不计">
      <span>模型 <b data-model-share>${shares.model}</b> · <b data-model-time>${escapeText(shares.modelTime)}</b></span>
      <span>工具 <b data-tool-share>${shares.tool}</b> · <b data-tool-time>${escapeText(shares.toolTime)}</b></span>
    </div>`;
}
function sessionView(task?: PanelTask) {
  return (
    pair("模型", settings.current.model || "—", "mono") +
    pair("协议", settings.current.protocol || "—", "mono") +
    pair("会话", settings.conversation || "—", "mono") +
    pair("全局键鼠", settings.globalInput === true ? "已开启" : settings.globalInput === false ? "已关闭" : "—") +
    pair("结束状态", task?.phase || "—") +
    (settings.tracePath ? pair("本机轨迹", settings.tracePath, "mono") : "") +
    (settings.traceError ? pair("记录异常", settings.traceError, "warn") : "") +
    (settings.tracePath ? note("轨迹可能包含任务内容、界面文字和模型思考，分享前请检查。") : "")
  );
}
function debugView() {
  const labels = ["轨迹", "事件", voiceEnabled() ? "音视频" : "画面", "会话", "耗时"];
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
      if (voiceEnabled())
        content +=
          pair("音频", audioStatus()) +
          pair("语音提交", isRealtime() ? "停顿约 1.2 秒自动发送" : "标点、稳定短语或短暂停顿提前提交，约 1.2 秒定稿");
      break;
    case 3:
      content = sessionView(task);
      break;
    case 4:
      content = timingView(task);
      break;
  }
  const metric = (name: string, value: string, unit = "") =>
    `<span>${name} <strong class="mono">${value}</strong> ${unit}</span>`;
  const copyRound = task?.selected?.reasoning ? "复制本轮轨迹（含模型思考）" : "复制本轮轨迹";
  return `<aside class="debug"><div class="tabs row">${tabs}${gap}${icon("copyLog", "copy", ui.tab === 0 ? copyRound : "复制当前调试信息")}</div>
    <div id="details">${content}<div class="metrics">${metric("工具", valueOfMetric(task?.count), "次")}${divider}
      ${metric("纠偏", valueOfMetric(task?.corrections), "次")}${divider}${metric("Token", valueOfMetric(task?.tokens))}${divider}
      ${metric("耗时", "<span data-duration>—</span>")}</div></div></aside>`;
}
