# 模型服务与截图复用 · Model services and screenshot reuse

桌面助手的「选项 → 设置 → 推理强度」提供两个开关。深度思考默认开启，同时控制前台规划、复核与后台推理。快速操作默认关闭，控制前台连续操作的推理强度。关闭时优先关闭推理，否则用接口支持的最低档。修改在空闲时生效，保留前后台会话，并保存到共享配置的 `async_agent.reasoning` 下，对应 `high` 和 `fast` 两个布尔值。已知不支持调档的模型沿用服务默认。未识别的兼容端点使用标准 high / none 参数，需服务端支持。

本版桌面助手的前后台均只开放 Chat Completions 和 Responses。下表中的其他原生协议仅适用于独立 Async Agent 接口。

Under Options → Settings → Reasoning effort, Deep thinking controls foreground planning and reviews as well as background execution. It defaults to high. Quick actions controls continuous foreground actions and defaults to off or the lowest available effort. Changes made while idle preserve both conversations. The preferences persist as `async_agent.reasoning.high` and `async_agent.reasoning.fast`. Known fixed-effort models keep their provider defaults. Other unrecognized compatible endpoints must support standard high / none values.

Both desktop modes support Chat Completions and Responses only. Other native protocols below are available through the standalone Async Agent API.

桌面助手需要能读图并返回流式文本的模型。填写服务地址、模型 ID 和该服务的密钥。完整路径可自动识别协议，路径与手选协议冲突时会报错。下表列出[客户端映射](providers.py)示例，实际可用性取决于模型版本、地域和账号权限。

Choose a vision model with streaming text output. Enter its endpoint, model ID and credentials. A full method URL selects the protocol automatically. A conflicting selection raises an error. The examples cover [client mappings](providers.py). Availability depends on model version, region and account permissions.

| 服务与官方资料 · Service and reference | 接口 · Protocol | 快档 → 深度档示例 · Fast → High | 截图复用与文件有效期 · Reuse and file lifetime |
| --- | --- | --- | --- |
| [DeepSeek Flash](https://api-docs.deepseek.com/zh-cn/guides/vision/) | Chat Completions, [Responses](https://api-docs.deepseek.com/guides/responses_api/) | [off → high](https://api-docs.deepseek.com/guides/thinking_mode/) | [file_id · 1 h](https://api-docs.deepseek.com/zh-cn/guides/files_api/) |
| [百炼 Qwen4 35B A3B](https://help.aliyun.com/zh/model-studio/deep-thinking) | Chat Completions, [Responses](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-responses) | none → high | Chat only · [oss:// · 48 h](https://help.aliyun.com/zh/model-studio/get-temporary-file-url) |
| [OpenAI GPT-5.4](https://developers.openai.com/api/docs/guides/reasoning) | Chat Completions, [Responses](https://developers.openai.com/api/docs/guides/images-vision) | none → high | Responses only · [file_id · 1 h](https://developers.openai.com/api/reference/resources/files/methods/create) |
| [火山方舟 Ark Doubao Seed 2](https://docs.volcengine.com/docs/ark/image-understanding?lang=zh) | Chat Completions, Responses | [off / minimal → high](https://docs.volcengine.com/docs/ark/model-list?lang=zh) | [file_id · 24 h + 1 min](https://docs.volcengine.com/docs/ark/upload-files-api?lang=zh) |
| [Anthropic Claude Sonnet 4.6](https://platform.claude.com/docs/en/build-with-claude/thinking/adaptive) | Messages | off → adaptive high | [file_id · 1 h](https://platform.claude.com/docs/en/build-with-claude/files) |
| [Google Gemini 2.5 Pro](https://ai.google.dev/gemini-api/docs/thinking) | streamGenerateContent | 128 → 8192 tokens | [fileUri · 48 h](https://ai.google.dev/gemini-api/docs/files) |
| [OpenRouter](https://www.openrouter.ai/docs/guides/overview/multimodal/image-understanding) | Chat Completions, Responses | [按模型 · model dependent](https://www.openrouter.ai/docs/api_reference/responses/reasoning) | 内联 · inline |

## 数据与故障处理

- 委托、对话、操作回执、无障碍树及截图会发给所选服务。仅对已识别的官方 HTTPS 接口与模型启用文件复用。自定义网关使用内联图，不会按模型名转发到厂商。设 `CUA_SCREEN_IMAGES=inline` 可关闭额外上传，推理请求仍含图片。
- 每张新图先内联，后台按内容去重上传。百炼限北京与新加坡的 `dashscope.aliyuncs.com` 和 `dashscope-intl.aliyuncs.com` 兼容接口，须取得同模型的私有上传凭证且 OSS 主机匹配。上传表单不带模型密钥。方舟和 Gemini 仅复用处理完成的文件。
- 上传未完成、失败或临近过期时保留原图。模型在流开始前明确拒绝文件 ID 时，同一请求改用原图重发一次，本会话后续内联。重置或关闭时尽力删除本会话取得的文件 ID。百炼临时 URL 自动过期。表中时长是申请的有效期或厂商规定的期限，不保证底层数据或日志届时已清除。
- **测试连接**使用随机生成的双色图片，不读取桌面或麦克风，可能产生费用。核对颜色、流式结束标记和适用的快慢档参数。查看结果中的文件引用或内联回退说明。连接测试不能确认真实任务完成率。

## Data and failure handling

- The chosen service receives the task, conversation, action receipts, accessibility tree and screenshots. Only recognized official HTTPS endpoints and models qualify for uploads. Custom gateways use inline images. Model names never redirect credentials or images to another service. Set `CUA_SCREEN_IMAGES=inline` to disable extra uploads. Inference still includes images.
- New images go inline immediately. Background uploads deduplicate by content. DashScope requires a model-specific private policy and a matching OSS host for the Beijing or Singapore endpoint listed above. The signed form omits the model API key. Ark and Gemini references require active files.
- Pending, failed or nearly expired uploads keep their original images inline. An explicit invalid file ID before streaming triggers one inline retry and disables references for that conversation. Reset and close attempt to delete only IDs issued to this conversation. DashScope URLs expire automatically. File lifetimes do not guarantee erasure of underlying data or logs.
- **Test connection** uses synthetic two-color images without desktop or microphone access. Calls may incur charges. It checks color order, stream completion and applicable effort settings. Check whether it reports a verified reference or inline fallback. Success does not establish desktop task accuracy.

## 离线测试 · Offline tests

在已安装项目测试依赖的仓库根目录执行。Run from the repository root with test dependencies installed. These tests use mock transports.

```sh
python -m pytest -o addopts='' computer_use_agent/async_agent/tests
```
