// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

const modelSetup = {
  page: "" as "" | "form" | "list",
  editing: undefined as ModelChoice | undefined,
  realtime: false,
  fromList: false,
  deleting: "",
  pending: "",
  request: "",
};

const modelPresets: Record<string, [string, string]> = {
  custom: ["", ""],
  ark: ["https://ark.cn-beijing.volces.com/api/v3", ""],
  openrouter: ["https://openrouter.ai/api/v1", ""],
  openai: ["https://api.openai.com/v1", "gpt-4o-mini"],
  deepseek: ["https://api.deepseek.com/beta", "deepseek-flash"],
  dashscope: ["https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen4-35b-a3b"],
};

const protocols: Record<string, string> = {
  chat_completions: "Chat Completions", responses: "Responses", realtime: "Realtime",
};

function capabilityText(caps?: PanelEvent) {
  if (caps?.vision === "unsupported") return t("不支持截图，请更换视觉模型");
  if (caps?.vision === "unknown") return t("请测试模型能否识别截图");
  if (caps?.images === "inline" || caps?.effort === "default") return t("此模型响应可能较慢");
  return "";
}

let inspectTimer = 0;
function inspectModel() {
  if (!settings.asyncAgent || settings.chatOnly || !bridge.send) return;
  const { baseUrl, protocol } = modelConnection();
  const model = modelInput("modelName").value.trim();
  const request = modelSetup.request = crypto.randomUUID();
  window.clearTimeout(inspectTimer);
  element("capabilityHint").textContent = "";
  if (protocol === "realtime" || !baseUrl || !model) return;
  inspectTimer = window.setTimeout(() => {
    bridge.send({ action:"model_capabilities", request, baseUrl, model, protocol });
  }, 160);
}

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
    const tag = [current && t("当前"), preferred && t("默认"), backgroundOnly(choice) && t("仅后台")].filter(Boolean).join(" · ");
    const title = `<div class="row"><strong class="grow ellipsis" title="${name}">${name}</strong>
      <span class="accent-ink">${tag}</span></div>`;
    if (!current && deleting === choice.id) {
      const prompt = choice.protocol === "chat_completions"
        ? t("确认从桌面助手和完整模式中删除此模型及其已存密钥？")
        : t("确认删除此模型及其已存密钥？");
      return `<section>${title}<p class="modelNote">${prompt}</p>
        <div class="row">${button("cancelDelete", t("取消"), t("取消删除"))}
          ${button("confirmDelete-" + index, t("确认删除"), t("确认删除"), "danger")}</div></section>`;
    }
    const protocol = protocols[choice.protocol || "chat_completions"];
    const model = choice.label !== choice.model ? choice.model : "";
    const details = [model, protocol, choice.baseUrl].filter(Boolean).join(" · ");
    return `<section>${title}<div class="modelNote" title="${escapeText(details)}">${escapeText(details)}</div>
      <div class="row">
        ${choice.editable ? button("edit-" + index, t("编辑"), t("编辑模型")) : ""}
        ${preferred || backgroundOnly(choice) ? "" : button("default-" + index, t("设为默认"), t("启动时使用此模型"))}
        ${current || settings.models.length === 1 ? "" : button("delete-" + index, t("删除"), t("删除模型"), "danger")}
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
  if (baseUrl !== (existing.baseUrl ?? "")) return t("地址已更改");
  if (protocol === "realtime" && existing.provider && existing.provider.toLowerCase() !== provider)
    return t("服务商已更改");
  return "";
}

function syncKeyHint() {
  const key = modelInput("apiKey");
  const choice = modelSetup.editing;
  if (!choice?.hasKey) key.placeholder = t("无需认证时可留空");
  else if (modelInput("clearKey").checked) key.placeholder = t("保存后清除已存密钥");
  else if (savedKeyChange(modelConnection(), choice)) key.placeholder = t("输入新密钥或勾选清除");
  else key.placeholder = t("已保存，留空沿用");
}

function modelEntryError(fields: ModelFields, existing?: ModelChoice) {
  const { baseUrl, model, apiKey, clearKey } = fields;
  const realtime = fields.protocol === "realtime";
  const url = URL.canParse(baseUrl) ? new URL(baseUrl) : undefined;
  if (!url && (!realtime || baseUrl)) return t("请填写完整的服务地址。");
  if (url && realtime) {
    const local = ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname);
    if (url.protocol !== "wss:" && !(local && url.protocol === "ws:"))
      return t("实时地址应使用 wss://，本机服务也支持 ws://。");
  } else if (!realtime && !/^https?:\/\//i.test(baseUrl)) return t("请填写完整的 HTTP 或 HTTPS 服务地址。");
  if (url && (url.username || url.password || url.search || url.hash)) return t("请使用不含凭据、查询参数和片段的服务地址。");
  if (!model) return t("请填写模型名。");
  const change = savedKeyChange(fields, existing);
  if (change && !apiKey && !clearKey) return change + t("，请输入新的 API Key 或勾选清除已存密钥。");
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
    option.hidden = realtime ? !["openai", "dashscope"].includes(option.value)
      : !settings.asyncAgent && !["custom", "openai", "dashscope", "deepseek"].includes(option.value);
  if (provider.selectedOptions[0]?.hidden) provider.value = "openai";
  const workspace = realtime && provider.value === "dashscope";
  element("workspaceFields").hidden = !workspace;
  modelInput("baseUrl").required = !realtime;
  modelInput("modelName").placeholder = realtime ? t("实时模型 ID") : t("支持图片与流式输出的模型 ID");
  modelInput("baseUrl").placeholder = workspace ? t("填写工作空间 ID 或完整地址") :
    realtime ? realtimeUrl : "https://example.com/v1";
  const hint = element("modelHint");
  const saveOnly = realtime && settings.asyncAgent && modelSetup.editing?.id !== settings.current.id;
  element("saveModel").textContent = saveOnly ? t("保存配置") : t("保存并使用");
  if (realtime && settings.asyncAgent) {
    hint.textContent = t("实时模型仅支持后台操作。测试仅建立连接，开麦后会发送原始语音与共享画面。");
  } else if (realtime) {
    hint.textContent = t("测试仅建立实时连接。开麦后，所选服务会收到原始语音与共享画面。");
  } else if (settings.asyncAgent) {
    hint.textContent = t("测试发送合成图和文字。前台使用全局键鼠，执行时会发送指令、截图和无障碍信息。");
  } else {
    hint.textContent = t("测试仅发送示例图片与文字。执行任务时，所选服务会收到指令和桌面画面。");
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
  protocol.disabled = settings.chatOnly || !!(choice && backgroundOnly(choice));
  for (const option of protocol.options) {
    option.hidden = settings.chatOnly ? option.value !== "chat_completions" :
      settings.asyncAgent ? !!choice && !backgroundOnly(choice) && option.value === "realtime" : option.value === "auto";
  }
  protocol.value = settings.chatOnly ? "chat_completions" : choice?.protocol || (settings.asyncAgent ? "auto" : "chat_completions");
  modelSelect("region").value = choice?.region || "cn-beijing";
  modelInput("workspaceId").value = choice?.workspaceId ?? "";
  syncProtocol();
  modelInput("apiKey").value = "";
  modelInput("clearKey").checked = false;
  syncKeyHint();
  inspectModel();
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
  element("modelTitle").textContent = !form ? t("管理模型") : modelSetup.editing ? t("编辑模型") : first ? t("配置首个模型") : t("添加模型");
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
  modelFeedback(action === "test_model" ? t("正在测试连接…") : t("正在保存…"));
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
  if (command === "default" && !backgroundOnly(choice)) modelCommand("default_model", choice.id);
  if (choice.id === settings.current.id) return;
  if (command === "delete") modelSetup.deleting = choice.id;
  if (command === "confirmDelete" && modelSetup.deleting === choice.id) modelCommand("delete_model", choice.id);
}

function modelResult(event: PanelEvent) {
  if (!modelSetup.pending || event.request !== settings.switching) return;
  const connected = settings.asyncAgent && modelSetup.pending === "test_model" && event.success;
  const saved = modelSetup.pending === "save_model";
  settings.switching = modelSetup.pending = "";
  if (event.success) {
    modelSetup.deleting = "";
    if (Array.isArray(event.models)) {
      settings.models = event.models as ModelChoice[];
      settings.current = settings.models.find(model => model.id === settings.current.id) ?? settings.current;
      for (const id of drafts.keys()) {
        if (!settings.models.some(m => m.id === id)) drafts.delete(id);
      }
    }
    if (typeof event.defaultModel === "string") settings.defaultModel = event.defaultModel;
    if (saved && !settings.current.id) {
      closeModelSettings();
      ui.menu = "model";
    } else if (saved) showModelList();
  }
  modelFeedback(connected ? t("连接成功") : hostText(event.text), !event.success);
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
    if (event.target === provider && settings.asyncAgent && !settings.chatOnly && !wasRealtime) protocol.value = "auto";
    syncProtocol();
    // Chat Completions and Responses share connection fields.
    if (event.target === protocol && wasRealtime === modelSetup.realtime) return inspectModel();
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
    inspectModel();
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
    if (event.target === baseUrl || event.target === modelInput("modelName")) inspectModel();
    modelFeedback();
    fitWindow();
  });
}
