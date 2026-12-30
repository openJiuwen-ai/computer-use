// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

const modelSetup = {
  page: "" as "" | "form" | "list",
  editing: undefined as ModelChoice | undefined,
  realtime: false,
  fromList: false,
  deleting: "",
  pending: "",
};

const modelPresets: Record<string, [string, string]> = {
  custom: ["", ""],
  openai: ["https://api.openai.com/v1", "gpt-4o-mini"],
  deepseek: ["https://api.deepseek.com/beta", "deepseek-flash"],
  dashscope: ["https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen4-35b-a3b"],
};

const realtimeUrl = "wss://api.openai.com/v1/realtime";

function workspaceEndpoint(id: string, region: string) {
  if (!/^[a-zA-Z0-9-]{1,63}$/.test(id)) return "";
  return `wss://${id}.${region}.maas.aliyuncs.com/api-ws/v1/realtime`;
}

function modelProvider(choice?: Partial<ModelChoice>) {
  if (choice?.protocol === "realtime") return choice.provider?.toLowerCase() === "dashscope" ? "dashscope" : "openai";
  return Object.keys(modelPresets).find(id => modelPresets[id][0] === choice?.baseUrl) ?? "custom";
}

function modelListView(deleting = "") {
  return settings.models.map((choice, index) => {
    const current = choice.id === settings.current.id;
    const preferred = choice.id === settings.defaultModel;
    const name = escapeText(modelName(choice));
    const tag = [current && "当前", preferred && "默认"].filter(Boolean).join(" · ");
    const title = `<div class="row"><strong class="grow ellipsis" title="${name}">${name}</strong>
      <span class="accent-ink">${tag}</span></div>`;
    if (!current && deleting === choice.id) {
      const prompt = choice.protocol === "chat_completions"
        ? "确认从桌面助手和完整模式中删除此模型及其已存密钥？"
        : "确认删除此模型及其已存密钥？";
      return `<section>${title}<p class="modelNote">${prompt}</p>
        <div class="row">${button("cancelDelete", "取消", "取消删除")}
          ${button("confirmDelete-" + index, "确认删除", "确认删除", "danger")}</div></section>`;
    }
    const protocol = choice.protocol === "realtime" ? "Realtime" :
      choice.protocol === "responses" ? "Responses" : "Chat Completions";
    const model = choice.label !== choice.model ? choice.model : "";
    const details = [model, protocol, choice.baseUrl].filter(Boolean).join(" · ");
    return `<section>${title}<div class="modelNote" title="${escapeText(details)}">${escapeText(details)}</div>
      <div class="row">
        ${choice.editable ? button("edit-" + index, "编辑", "编辑模型") : ""}
        ${preferred ? "" : button("default-" + index, "设为默认", "启动时使用此模型")}
        ${current ? "" : button("delete-" + index, "删除", "删除模型", "danger")}
      </div></section>`;
  }).join("");
}

interface ModelConnection {
  baseUrl: string;
  protocol: string;
  provider: string;
}

interface ModelFields extends ModelConnection {
  model: string;
  apiKey: string;
  clearKey: boolean;
}

function modelConnection(): ModelConnection {
  return {
    baseUrl: modelInput("baseUrl").value.trim(),
    protocol: modelSelect("protocol").value,
    provider: modelSelect("provider").value,
  };
}

function savedKeyChange({ baseUrl, protocol, provider }: ModelConnection, existing?: ModelChoice) {
  if (!existing?.hasKey) return "";
  if (baseUrl !== (existing.baseUrl ?? "")) return "地址已更改";
  if (protocol === "realtime" && existing.provider && existing.provider.toLowerCase() !== provider)
    return "服务商已更改";
  return "";
}

function syncKeyHint() {
  const key = modelInput("apiKey");
  const choice = modelSetup.editing;
  if (!choice?.hasKey) key.placeholder = "无需认证时可留空";
  else if (modelInput("clearKey").checked) key.placeholder = "保存后清除已存密钥";
  else if (savedKeyChange(modelConnection(), choice)) key.placeholder = "输入新密钥或勾选清除";
  else key.placeholder = "已保存，留空沿用";
}

function modelEntryError(fields: ModelFields, existing?: ModelChoice) {
  const { baseUrl, model, apiKey, clearKey } = fields;
  const realtime = fields.protocol === "realtime";
  const url = URL.canParse(baseUrl) ? new URL(baseUrl) : undefined;
  if (!url && (!realtime || baseUrl)) return "请填写完整的服务地址。";
  if (url && realtime) {
    const local = ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname);
    if (url.protocol !== "wss:" && !(local && url.protocol === "ws:"))
      return "实时地址应使用 wss://，本机服务也支持 ws://。";
  } else if (!realtime && !/^https?:\/\//i.test(baseUrl)) return "请填写完整的 HTTP 或 HTTPS 服务地址。";
  if (url && (url.username || url.password || url.search || url.hash)) return "请使用不含凭据、查询参数和片段的服务地址。";
  if (!model) return "请填写模型名。";
  const change = savedKeyChange(fields, existing);
  if (change && !apiKey && !clearKey) return change + "，请输入新的 API Key 或勾选清除已存密钥。";
  return "";
}

function modelInput(id: string) {
  return document.getElementById(id) as HTMLInputElement;
}

function modelSelect(id: string) {
  return document.getElementById(id) as HTMLSelectElement;
}

function syncProtocol() {
  const provider = modelSelect("provider");
  const realtime = modelSelect("protocol").value === "realtime";
  modelSetup.realtime = realtime;
  for (const option of provider.options)
    option.hidden = realtime && !["openai", "dashscope"].includes(option.value);
  if (provider.selectedOptions[0]?.hidden) provider.value = "openai";
  const workspace = realtime && provider.value === "dashscope";
  element("workspaceFields").hidden = !workspace;
  modelInput("baseUrl").required = !realtime;
  modelInput("modelName").placeholder = realtime ? "实时模型 ID" : "支持图片与流式输出的模型 ID";
  modelInput("baseUrl").placeholder = workspace ? "填写工作空间 ID 或完整地址" :
    realtime ? realtimeUrl : "https://example.com/v1";
  const hint = element("modelHint");
  if (realtime) {
    hint.textContent = "测试仅建立实时连接。开麦后，所选服务会收到原始语音与共享画面。";
  } else if (settings.asyncAgent) {
    hint.textContent = "测试仅发送示例图片与文字。桌面助手可操作全局键鼠，并向模型发送指令、截图和无障碍信息。";
  } else {
    hint.textContent = "测试仅发送示例图片与文字。执行任务时，所选服务会收到指令和桌面画面。";
  }
}

function modelFeedback(text = "", error = false) {
  const status = element("modelStatus");
  status.textContent = text;
  status.className = error ? "warn" : "accent-ink";
}

function openModelForm(choice?: ModelChoice) {
  modelSetup.fromList = modelSetup.page === "list";
  modelSetup.page = "form";
  modelSetup.editing = choice;
  modelSetup.deleting = "";
  ui.menu = "";
  modelSelect("provider").value = modelProvider(choice);
  modelInput("baseUrl").value = choice?.baseUrl ?? "";
  modelInput("modelName").value = choice?.model ?? "";
  modelInput("modelLabel").value = choice?.label === choice?.model ? "" : choice?.label ?? "";
  const protocol = modelSelect("protocol");
  protocol.disabled = settings.chatOnly;
  for (const option of protocol.options) option.hidden = settings.chatOnly && option.value !== "chat_completions";
  protocol.value = settings.chatOnly ? "chat_completions" : choice?.protocol || "chat_completions";
  modelSelect("region").value = choice?.region || "cn-beijing";
  modelInput("workspaceId").value = choice?.workspaceId ?? "";
  syncProtocol();
  modelInput("apiKey").value = "";
  modelInput("clearKey").checked = false;
  syncKeyHint();
  element("clearKeyLabel").hidden = !choice?.hasKey;
  modelFeedback(choice?.id === settings.current.id ? settings.configError : "", true);
}

function showModelList() {
  modelSetup.page = "list";
  modelSetup.deleting = "";
  modelSetup.editing = undefined;
  modelInput("apiKey").value = "";
  modelFeedback();
}

function closeModelSettings() {
  modelSetup.page = "";
  modelSetup.editing = undefined;
  modelSetup.deleting = modelSetup.pending = "";
  modelInput("apiKey").value = "";
}

function renderModelSettings() {
  const form = modelSetup.page === "form";
  const pending = !!modelSetup.pending;
  const first = !settings.models.length;
  element("modelTitle").textContent = !form ? "管理模型" : modelSetup.editing ? "编辑模型" : first ? "配置首个模型" : "添加模型";
  element("cancelModel").hidden = first;
  const voice = element("firstVoiceSettings") as HTMLButtonElement;
  voice.hidden = !first || !voiceEnabled();
  voice.disabled = !!voiceRestriction();
  document.querySelector<HTMLButtonElement>("#cancelModel")!.disabled = pending;
  element("modelForm").hidden = !form;
  element("modelList").hidden = form;
  for (const section of document.querySelectorAll<HTMLFieldSetElement>("#modelSettings fieldset"))
    section.disabled = pending;
  if (!form) update(element("modelRows"), modelListView(modelSetup.deleting));
}

function modelCommand(action: string, modelId: string, fields: PanelEvent = {}) {
  const request = crypto.randomUUID();
  settings.switching = request;
  modelSetup.pending = action;
  modelFeedback(action === "test_model" ? "正在测试连接…" : "正在保存…");
  bridge.send({ action, request, modelId, ...fields });
}

function modelAction(action: string) {
  if (settings.switching || !settings.manageModels || sessionRestriction()) return;
  if (action === "addModel") return openModelForm();
  if (action === "manageModels") return showModelList();
  if (action === "cancelModel") {
    if (modelSetup.deleting) modelSetup.deleting = "";
    else if (modelSetup.page === "form" && modelSetup.fromList) showModelList();
    else if (settings.models.length) closeModelSettings();
    return;
  }
  if (modelSetup.page === "form" && (action === "testModel" || action === "saveModel")) {
    const connection = modelConnection();
    const region = modelSelect("region").value;
    const workspaceId = modelInput("workspaceId").value.trim();
    const workspace = connection.protocol === "realtime" && connection.provider === "dashscope";
    const fields = {
      ...connection,
      model: modelInput("modelName").value.trim(),
      label: modelInput("modelLabel").value.trim(),
      ...(workspace ? { workspaceId, region } : {}),
      apiKey: modelInput("apiKey").value.trim(),
      clearKey: modelInput("clearKey").checked,
    };
    const error = modelEntryError(fields, modelSetup.editing);
    if (error) return modelFeedback(error, true);
    modelCommand(action === "testModel" ? "test_model" : "save_model", modelSetup.editing?.id ?? "", fields);
    return;
  }
  if (modelSetup.page !== "list") return;
  if (action === "cancelDelete") modelSetup.deleting = "";
  const [command, index] = action.split("-");
  const choice = settings.models[Number(index)];
  if (!choice) return;
  if (command === "edit" && choice.editable) openModelForm(choice);
  if (command === "default") modelCommand("default_model", choice.id);
  if (choice.id === settings.current.id) return;
  if (command === "delete") modelSetup.deleting = choice.id;
  if (command === "confirmDelete" && modelSetup.deleting === choice.id) modelCommand("delete_model", choice.id);
}

function modelResult(event: PanelEvent) {
  if (!modelSetup.pending || event.request !== settings.switching) return;
  settings.switching = modelSetup.pending = "";
  if (event.success) {
    modelSetup.deleting = "";
    if (Array.isArray(event.models)) {
      settings.models = event.models;
      for (const id of drafts.keys()) {
        if (!settings.models.some(m => m.id === id)) drafts.delete(id);
      }
    }
    if (typeof event.defaultModel === "string") settings.defaultModel = event.defaultModel;
  }
  modelFeedback(asText(event.text), !event.success);
}

function bindModelForm() {
  for (const select of document.querySelectorAll("#modelForm select")) {
    select.insertAdjacentHTML("afterend", symbolPath("down"));
  }
  const key = modelInput("apiKey");
  const clear = modelInput("clearKey");
  const baseUrl = modelInput("baseUrl");
  const workspace = modelInput("workspaceId");
  const provider = modelSelect("provider");
  const protocol = modelSelect("protocol");
  const region = modelSelect("region");
  function preset(event: Event) {
    const wasRealtime = modelSetup.realtime;
    syncProtocol();
    // Chat Completions and Responses share connection fields.
    if (event.target === protocol && wasRealtime === modelSetup.realtime) return;
    let [url, model] = modelPresets[provider.value];
    if (modelSetup.realtime) {
      [url, model] = provider.value === "dashscope"
        ? [workspaceEndpoint(workspace.value, region.value), "qwen3.8-omni-flash-realtime"]
        : [realtimeUrl, "gpt-realtime"];
    }
    baseUrl.value = url;
    modelInput("modelName").value = model;
    key.value = "";
    clear.checked = false;
    syncKeyHint();
    fitWindow();
  }
  provider.addEventListener("change", preset);
  protocol.addEventListener("change", preset);
  element("modelForm").addEventListener("input", event => {
    if (event.target === clear && clear.checked) key.value = "";
    if (event.target === key && key.value) clear.checked = false;
    if (event.target === workspace || event.target === region) {
      baseUrl.value = workspaceEndpoint(workspace.value.trim(), region.value);
    }
    if (event.target === baseUrl || event.target === workspace || event.target === region) {
      key.value = "";
      clear.checked = false;
      if (!modelSetup.realtime) provider.value = modelProvider({ baseUrl: baseUrl.value });
    }
    syncKeyHint();
    modelFeedback();
    fitWindow();
  });
}
