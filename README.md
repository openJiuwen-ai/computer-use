<div align="center">

**Computer Use · openJiuwen**

<h1>Your agent has a plan.<br> Give it a desktop.</h1>

openJiuwen's cross-platform desktop companion.<br>
Read the screen. Use the app. Check the result.

[**Get started →**](#get-started) &nbsp; · &nbsp; [MCP](docs/mcp.en.md) &nbsp; · &nbsp; [DeepAgent](docs/deepagent.en.md) &nbsp; · &nbsp; [Benchmark](#benchmark) &nbsp; · &nbsp; [简体中文](README_CN.md)

| Baba Is You · Puzzle gameplay | Blender · Scene editing |
| :---: | :---: |
| ![Selected Baba Is You gameplay frames: moving, pushing rocks, navigating obstacles, and reaching the victory screen.](docs/assets/baba-is-you-preview.gif) | [![Blender highlights: shaping the pedestal, setting the sphere's material, and rotating the orbital ring.](docs/assets/jiuwen-cua-blender-preview.gif)](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |
| [Reach the flag](docs/assets/baba-is-you-preview.gif) | [View or download the full demo ↗](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |

<sub>Both are edited demos; playback length does not represent actual task duration.</sub>

**macOS · Windows · Linux**

</div>

## Introduction

Your model chooses the next move. **The control engine carries it out on the desktop.**

**Read.** Get an app's accessibility tree and screenshots. Use control names, observed references, or points from the image.

**Act.** Click, type, scroll, and drag through `Computer → App → Element`. On macOS and Windows, App / Element operations prefer background or directed input by default. Opt in to [experimental foreground input](docs/mcp.en.md#experimental-foreground-input) with `Computer(input_mode="foreground")` to bring the target window forward before reading it and use the system mouse and keyboard for input.

**Check.** Check the receipt and resulting observation. Read again if you need more evidence to verify the task.

## Get started

### For your agent

Send the appropriate prompt to a coding agent that can edit your project and run commands:

**Connect over MCP:**

```text
Read https://gitcode.com/openJiuwen/computer-use/blob/main/docs/mcp.en.md, follow its instructions to build and install Computer Use from source, connect it to the agent I am using over MCP, and verify the integration.
```

**Integrate DeepAgent:**

```text
Read https://gitcode.com/openJiuwen/computer-use/blob/main/docs/deepagent.en.md, follow its instructions to build and install Computer Use from source, integrate Computer Use DeepAgent into this project, and verify the integration.
```

### For you

| Bring your… | Use | Start here |
| :--- | :--- | :--- |
| MCP-compatible agent | **MCP** | [Connect desktop tools](docs/mcp.en.md#3-connect-your-agent) |
| Python code | **SDK** | The complete example below; [full reference](computer_use_engine/__init__.pyi) |
| openJiuwen application | **DeepAgent** | [Integrate with your app](docs/deepagent.en.md) |
| Desktop text input and voice on Windows and macOS | **openJiuwen CUA** | [Start the floating panel](#openjiuwen-cua-floating-panel) |
| Text tasks, streaming audio and images | **Qwen Omni Realtime / OpenAI Realtime** | [Window observation and desktop tools (中文)](docs/realtime.md) |

**Start with MCP.** Run it on the computer you want to operate, with a logged-in, unlocked graphical desktop. Prepare your platform's toolchain and dependencies with the [build guide](docs/build-from-source.en.md), then:

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

<details>
<summary><strong>Connect your MCP client</strong></summary>

For clients that accept `mcpServers`, add:

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use/.venv/bin/computer-use-mcp",
      "args": [],
      "env": { "PYTHONSAFEPATH": "1" }
    }
  }
}
```

Replace `command` with the executable's absolute path in your checkout. On Windows, use `C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe`. Enable the connector and reconnect MCP. Your client should discover `computer_use` and `computer_use_reset`; both your client and model must support image input to use screenshots. [Full setup guide →](docs/mcp.en.md#3-connect-your-agent)

</details>

Then give your agent its first look:

> Use computer_use to list the running apps, then inspect the app window I specify.

For DeepAgent, install with `--extra agent` instead of `--extra mcp`, then [configure your model](docs/deepagent.en.md). Its CLI can also take tasks directly.

<details>
<summary><strong>Platform support and runtime requirements</strong></summary>

| Platform | Requirements |
| --- | --- |
| macOS | macOS 14.0+, Apple silicon or Intel. Accessibility permission is required to read and control apps; Screen Recording permission is required for screenshots. |
| Windows | Windows 10 version 1903 / Build 18362+ or Windows 11, x64. Requires .NET Framework 4.8 or 4.8.1. |
| Linux | glibc, x86_64 or ARM64. Requires PyGObject, AT-SPI 2, the graphical session's D-Bus, and X11 / xkbcommon. Screenshots and simulated mouse and keyboard input require X11. On Wayland, Computer Use can read accessibility trees and perform the accessibility actions exposed by apps. |

ComputerUseEngine and MCP support standard CPython 3.11–3.15; DeepAgent supports 3.11–3.13. The Linux driver also needs a system Python 3.11+ that can load PyGObject. Debian 13's AT-SPI has been verified; Debian 12's version can time out during app enumeration. Prebuilt wheels must match the operating system, architecture, and applicable glibc requirements. See the [platform build guides](docs/build-from-source.en.md).

</details>

<details>
<summary><strong>Run the complete Python example</strong></summary>

After installing above, save this as `try_desktop.py` and run `uv run --python 3.12 --no-sync python try_desktop.py`. Choose an app and a control from the printed observations.

```python
from computer_use import Computer

with Computer() as computer:
    for item in computer.list_apps():
        print(item.id, item.display_name)

    app = computer.app(int(input("App ID: ")))
    print(app.read().text)

    target = int(input("Element ref: "))
    result = app.element(target).click()
    print(result.status)
    print(app.read().text)
```

For screenshots, use `app.read(view="both")`. MCP delivers text, images, and action receipts to the agent. Games and custom-drawn canvases can use [screenshot coordinates and global input](docs/mcp.en.md#4-interface-reference).

</details>

With the macOS parent driver, a host can set `COMPUTER_USE_MACOS_PASSIVE_WINDOW` to `pid:windowNumber` before driver launch. Only that exact window is excluded from desktop captures, window listings and occlusion checks. The host must keep this panel click-through and non-key during operation and restart the driver if the identity changes. Actual input routing is unchanged.

Glacial Wing marks clicks, drags and scrolling. The arrow body spans about 17 logical points. Extra drawing space protects the artwork at window edges. The arrow can turn inward near screen edges without shifting the click target.

The desktop assistant shows a pointer from the first desktop observation through the end of the turn, including model waits and keyboard input. On macOS, input connections share a single arrow. Moving the mouse or trackpad restores the system cursor. After one second without movement, Glacial Wing resumes at the current position if the system cursor can be hidden safely. Windows draws a blue ring around the visible system cursor and shows the Glacial Wing arrow when Windows hides the cursor. Ordinary SDK sessions keep per-action feedback. Set `COMPUTER_USE_POINTER=0` to turn off pointer feedback.

### openJiuwen CUA floating panel

The [macOS and Windows installers](PACKAGING.md#桌面助手安装包) open the [desktop panel](computer_use_agent/async_agent/README.md). Standard and Realtime models both start in foreground mode with global mouse and keyboard input enabled. When idle with the microphone off, choose **Front → Background** to disable global input and direct actions to specific apps. The modes retain separate chats. Both may send screenshots, accessibility data and history to the chosen service. Drag empty panel edges to move it. Choose **More → Settings → Language** to switch between Chinese and English.

The installers include SenseVoice Small for offline dictation. Under **More → Settings → Speech Recognition**, you can [verify a local model](docs/realtime.md#本机听写模型), use it in place or import it into the default cache.

For both modes, install with `--extra desktop --extra agent`, build the SDK, then run `uv run --no-sync openjiuwen-cua --async-agent`.

**Set up your first model.** If you launch the panel without a configured model, it opens **配置首个模型**. Select the provider, confirm the Base URL and model name, and enter an API key if required. An optional alias appears in menus. Requests use the model name. The panel detects [supported protocols and model features](computer_use_agent/async_agent/PROVIDERS.md) locally. Both desktop modes support Chat Completions and Responses. Choose Realtime to configure an [OpenAI or Model Studio connection](docs/realtime.md#在悬浮窗中配置模型).

Optionally click **测试连接**. The desktop panel sends synthetic color tiles to test vision and streaming. It also checks reasoning options and file references when applicable. Realtime opens a WebSocket and waits for session confirmation. Neither test captures your desktop or microphone. Service charges may apply. For a standard model, click **保存并使用** to start a session. For a new Realtime model, click **保存配置** to keep the current session, then select it from the model menu. Realtime works in both foreground and background and keeps the current execution mode. You can switch modes while idle with the microphone off.

**Switch and manage models.** While idle with the microphone off, click the model name. Select a model or choose **添加模型** to add one. A successful switch starts a fresh session and restores that model’s draft. Failure preserves the previous session. Under **管理模型**, edit models, delete inactive ones or choose **设为默认** on a standard or Realtime model. The new default takes effect on the next launch. Your current session and execution mode stay the same.

**Shared models.** Both panels use the top-level `models` catalog in `~/.computer-use/agent/config.yaml` and fall back to an existing `config.json`. New API keys go into your system credential store. Both panels use the same Chat Completions entries and key references, so edits and deletions affect both. Each mode retains its own desktop permissions.

**Local diagnostics** may contain screen content. See [retention and export](computer_use_agent/async_agent/DIAGNOSTICS.md). Summaries, details and images expire after 30, 7 and 3 days respectively. Use **More → Activity logs** to export a summary or explicitly include the remaining details.

#### Traditional Agent and native realtime mode

macOS 13+, Windows and Linux share an Electron and TypeScript interface and a Python Agent. All three support text tasks. Windows and macOS support on-device dictation for Mandarin and mixed Chinese-English speech in standard mode. Install Python 3.11–3.13, Node.js 22.12+ and npm. On macOS install the Xcode command line tools too.

```zsh
uv sync --python 3.12 --no-dev --extra live
uv run --no-sync computer-use-build
uv run --no-sync openjiuwen-cua --legacy
```

Realtime supports OpenAI and Model Studio (百炼) WebSocket endpoints. For Model Studio, entering the region and workspace ID fills in the URL. See [Realtime model setup](docs/realtime.md#在悬浮窗中配置模型). To initialize a file from the command line, run `uv run --no-sync computer-use-agent --init-config`.

The default compact view keeps the input visible and replaces Send with Stop during execution. You can draft the next task and send it after the current task ends. While listening or running a task, the input stays clear of hints and status messages. The panel shows the submitted task and current step. Clarification questions and blocked or unverified results appear near the input. Open **更多操作** to check permissions. Use `uv run --no-sync openjiuwen-cua --legacy --dev` to inspect transcripts, existing public output, tool arguments, receipts, events and reported usage by round without extra model calls.

On Windows and macOS, the title bar offers **新会话** and **更多操作** in the default view, and **新会话** and **收为状态条** in the developer view. Menus open in separate windows next to their buttons. Press Esc to dismiss the menu and keep the task running.

Double-click the title to collapse the panel. On Windows and macOS, both views keep their width and hide the Close button when collapsed. Click the arrow on the right to expand the panel. Close is at the top right on Windows and the top left on macOS and Linux. Closing cancels the task and exits. On macOS you can also double-click `openJiuwen CUA Live.command`. For one task directly on your desktop use `openjiuwen-cua --text 'Open Tencent Meeting'`.

The first launch installs locked dependencies and compiles the app under `~/.computer-use/desktop/`. Later launches reuse the cached build. Set `ELECTRON_MIRROR` if your network needs a mirror. macOS also builds and signs a local speech and foreground-window helper.

On macOS and Windows, both panels, their collapsed status bars and their dropdowns follow the system's light or dark appearance without a restart. Linux keeps the light theme. All three platforms use a translucent background by default and a solid one with reduced transparency or high contrast. On macOS, both panels keep the system shadow and their dropdowns use native blur.

In **调试 → 耗时**, blue bars show model requests and green bars show tool calls. The legend updates each category’s cumulative duration and share of the combined call time as the task runs. Overlapping calls count separately. Click **最长** or a completed step to inspect the round in **轨迹**. Hover or copy to see time ranges and tool call IDs. Standard mode measures between Agent hooks. Realtime mode measures model requests through the full response and desktop dispatch through the local result. The chart starts when host tracing begins. The footer clock starts when the panel starts the task. Gaps are uninstrumented. Unfinished steps are excluded from the longest duration.

To check driver status, open **更多操作 → 本机权限** in the default view or click the permission indicator in the developer view. Standard dictation on macOS only needs Microphone access. On Windows, allow desktop apps to access the microphone. Text input requires neither.

**Dictation model on macOS and Windows.** The default SenseVoice Small model (about 240 MB) supports Mandarin and mixed Chinese-English speech. You can supply your own compatible model and token list. The panel tests them by decoding a short silence locally. Standard mode uses a verified user cache first, then the model bundled with the desktop installer. If neither is available, it downloads and verifies the model in the background while text input stays available. Open **More → Speech Recognition** in the standard panel to [verify a local model](docs/realtime.md#本机听写模型), use it in place or import it into the default cache. You can also set `asr.model_dir` or run `openjiuwen-cua --import-voice DIR`. Recognition runs locally on the CPU without an API key. Agent warmup and task requests may incur charges.

**Optional speaker selection.** Run `uv run --extra live openjiuwen-cua --prepare-speakers` to download the [local models](docs/realtime.md#普通模式多人选声) (about 48 MB), then restart the standard-mode panel. Speakers can take turns without enrollment. During interruptions the panel tries to follow the current speaker. When two people start together it favors the louder voice. Only one transcript goes to the Agent. Selection and transcription can both make mistakes.

**Dictation.** Click the mic to start continuous listening. On Windows and macOS, standard mode shares clause detection, transcript corrections and model warmup. A clause can be submitted during speech or a short pause once two consecutive transcripts agree on it. A pause of about 1.2 seconds finalizes the phrase. Press Ctrl+Enter on Windows or ⌘ Enter on macOS to finish early. Muting still lets the decoder finish captured audio. On both platforms, realtime mode streams original audio after local speech detection. On Windows, the first realtime mic session prepares the Silero voice detector separately.

- Each complete phrase during execution adds to the current task. Listening continues for five seconds after the answer. A phrase started in that interval can finish. Nearby voices may also become task input. Text tasks leave the microphone off.
- Muting stops capture while the task continues. In standard mode, 停止任务 stops the task without changing microphone state. The next phrase starts a new task. With menus closed, Esc cancels the task and mutes the microphone. Check the desktop for any actions already dispatched.
- Muting during the first realtime recording cancels that unfinished phrase. In the developer view you can copy the reply or clear the display after a task ends.

**Launch options**

- Both the panel and `--text` can run scripts and work across applications within your Agent configuration and system permissions. Use a trusted model service. Set `allow_global_input: false` to disable global input. SDK calls such as `app.read(window=ref)` can still target a specific window.
- Linux follows the existing SDK capabilities. X11 can use `xprop` to identify the active window. Wayland support is limited to accessibility.
- Use `--config` with either entry point to select a `.yaml`, `.yml`, or `.json` file. For Model Studio, set `model` to `qwen4-35b-a3b`, configure your regional OpenAI-compatible `api_base` and supply `API_KEY` via the environment. Keep credentials out of the repository. The legacy `QWEN_BASE_URL` and `QWEN_API_KEY` pair accepts loopback endpoints only.
- For manual setup, put each connection under `models` and choose a startup entry with `default_model`. Each entry can specify a credential variable in `api_key_env`, a display name in `label` and a `protocol` of `chat_completions`, `responses` or `realtime`. Use `--model-id voice` to select a model from the [sample configuration](docs/examples/models.yaml) for a single launch. A separate `realtime.json` still works.

In standard mode, raw audio stays local. Instructions, conversation history and tool observations, potentially including screenshots, go to the model provider. The panel and one-shot entry default to `continuous_observation`. You can set it explicitly in the Agent configuration. Local preview changes are hints. SDK reads still verify effects and work without a preview. Streaming shows progress while tool dispatch waits for a complete call.

#### Optional realtime audio and video

The example lets you switch between Qwen4, Qwen Omni and OpenAI Realtime. Model Studio uses `DASHSCOPE_API_KEY` and also needs `DASHSCOPE_WORKSPACE_ID` for realtime. OpenAI Realtime uses `OPENAI_REALTIME_API_KEY`. Only the selected account needs credentials.

```sh
uv sync --python 3.12 --no-dev --extra live
uv run --no-sync openjiuwen-cua --config docs/examples/models.yaml
```

Realtime panel tasks enable desktop actions and follow the initial foreground window, then the window identified by tool observations. A verified target screenshot from the tool receipt can supply a missing frame. The host controls global input. Realtime tasks require explicit authorization through top-level `allow_global_input: true` in the shared configuration. Set `max_calls` to limit realtime tool calls.

Follow-up audio uses the same realtime connection and may incur charges. Switching from a realtime launch to standard mode uses built-in MCP with global input disabled. [Setup and tests (中文)](docs/realtime.md)

## Interactive examples

[Pick a note to inspect its accessibility tree](#how-the-agent-reads-a-window) · [Follow one Python program through three runs](#programmatic-computer-use)

To edit a note and watch the tree update, or change the Python and run it, download the demo and open it in a browser. Select **English** in the header. No SDK installation is needed. [Interactive demo (single HTML file)](docs/demos/computer-use.html) · [Offline ZIP](docs/demos/computer-use.zip)

### How the agent reads a window

`app.read(view="both")` returns a screenshot and an accessibility tree together. The tree supplies control roles, names and values. The engine uses control bounds, containment and alignment to compact the tree. It can also use OCR to locate text in the screenshot.

**Pick a note** to see the title and body the agent reads from that window.

<details>
<summary>Morning handover</summary>

```text
31 text field Note title, Value: Morning handover
32 text area Note body, Value: "The picking list is by the printer.\nCheck the carton count before handover."
```

The handover has two lines. The tree preserves the line break as `\n`.

</details>

<details>
<summary>Supplies to pick up</summary>

```text
31 text field Note title, Value: Supplies to pick up
32 text area Note body, Value: "Coffee beans, sticky notes and spare batteries."
```

After adding a black pen, the same editor still has reference `32`. The next observation reads back the new text.

```text
32 text area Note body, Value: "Coffee beans, sticky notes, spare batteries and a black pen."
```

<p><picture>
  <source media="(max-width: 650px)" srcset="docs/assets/readme/notes-en-mobile.webp">
  <img src="docs/assets/readme/notes-en.webp" alt="The notebook’s folders, note list and editor alongside its accessibility tree. The note body and tree entry 32 are highlighted together.">
</picture></p>

</details>

### How the agent acts on a window

**Which target do you want to click?** Pick one to see how the SDK locates it.

<details>
<summary>The Export button in the toolbar</summary>

The button has a name in the accessibility tree, so the agent can use it directly.

```python
app.element("Export").click()
```

</details>

<details>
<summary>Mounting hole H2 on the four-key keyboard PCB</summary>

When the board editor exposes the drawing as a single canvas, the agent can locate a hole in the window screenshot. In this 840 × 410 pixel illustration, H2 is in the lower right, centered at `(694, 300)`.

<img src="docs/assets/readme/macropad-h2.webp" width="630" alt="Four-key keyboard board with horizontal and vertical guides intersecting at mounting hole H2 in the lower right.">

```python
app.read(window=window_ref, view="both")
point = app.point((694, 300), window=window_ref)
app.click(at=point)
```

Here `app` and `window_ref` identify the selected app and window. Coordinates start at the top left of **that screenshot**. The SDK maps the point back to the window. The click receipt reports input dispatch. A fresh observation lets the agent check which item was selected. [Window targeting and input](docs/mcp.en.md#python-sdk)

</details>

<p><picture>
  <source media="(max-width: 540px)" srcset="docs/assets/readme/desktop-actions-mobile.webp">
  <img src="docs/assets/readme/desktop-actions.webp" alt="Exploded view of a folded cursor, a glass window and a coordinate plate. The SDK reads the window, maps a point from its screenshot, then clicks.">
</picture></p>

### Programmatic computer use

One `computer_use` MCP call runs the whole Python program. This loop syncs export settings, skips matching values with `continue` and reads back the window. Here `app` is bound to Export settings, and the field references come from that window’s observation.

```python
target = {531: "release", 532: "png", 533: 1440}

for ref, value in target.items():
    field = app.element(ref)
    text = str(value)
    if field.read_text().text == text:
        continue
    field.type_text(text, replace=True)

print(app.read(view="tree").text)
```

The fields start at `draft / png / 1080`. **How many fields will the program write?** Pick a run to see its trace.

<details>
<summary>Sync the settings for the first time</summary>

**4 reads, 2 writes.** The filename prefix `531` changes from `draft` to `release`, and the long edge `533` changes from `1080` to `1440`. Format `532` is already `png`, so the loop skips it. The fourth read inspects the whole window.

</details>

<details>
<summary>Run again with the same targets</summary>

**4 reads, 0 writes.** All three fields take the `continue` branch. The program still prints the window after the loop.

```text
0 window Export settings
	531 text field Filename prefix, Value: release
	532 text field Format, Value: png
	533 text field Long edge (px), Value: 1440
```

</details>

<details>
<summary>Now change the target long edge to 1080 × 2</summary>

**4 reads, 1 write.** Change `533: 1440` in the code to `533: 1080 * 2`. Python evaluates it to `2160`. Only the long edge needs updating, as the final observation shows.

```text
533 text field Long edge (px), Value: 2160
```

</details>

[Watch the first two runs step by step (GIF)](docs/assets/readme/program-en.gif) · [Download the editable Python demo (HTML)](docs/demos/computer-use.html)

In a tool script, write known steps in order. Each input runs immediately and returns a receipt. The SDK automatically shares the final observation across compatible writes.

```python
app.element(531).type_text("release", replace=True)
last = app.element(532).type_text("png", replace=True)
print(last.status)
```

Read `last.observation` when a decision depends on the UI. A matching `app.read()` also supplies the pending observation.
A later failure leaves earlier inputs in place. Check the original target before retrying. See [multi-step scripts](docs/mcp.en.md).

Use `control.state_in(observation)` to inspect a captured checkbox without another query.
When the app supplies a unique completion message, `status.read(until_text=expected, timeout_ms=1800)`
checks the same control and returns the last observation. If the app replaces its message
after each save, bind the stable status region containing it. Check the returned contents even after the wait.
[Multiple actions and delayed results](docs/mcp.en.md#multiple-actions-and-delayed-results)

### The morning warehouse picking list

Each morning a warehouse opens its desktop inventory app, filters orders awaiting shipment, sorts by bin and checks stock before printing. Tomorrow’s orders will be different. The filtering steps can be reused, while an order with a shortage needs a decision of its own.

<details>
<summary>Tomorrow’s orders arrive and the filtering rules are the same</summary>

With **Compile**, save the verified filtering and sorting steps as a parameterized method. The next shift can pass in a new date and process the batch with fewer planning steps and model calls. In the source SDK, `computer.document("compile")` explains how to write and verify these methods. [Workflow compilation design](https://gitcode.com/openJiuwen/computer-use/issues/4)

</details>

<details>
<summary>One of three order lines is short on stock</summary>

The slide demo flags that line for review and lets the other two proceed. The **Decisions** proposal describes how to delegate this one judgment to a model and continue processing the batch. [Task delegation design](https://gitcode.com/openJiuwen/computer-use/issues/5)

</details>

**Desktop recording** · Video coming soon.

## Inside Computer Use

MCP and DeepAgent connect your agent to ComputerUseEngine. Python can call it directly. Native drivers carry the operation into macOS, Windows, and Linux.

![Architecture: external agents and DeepAgent connect through MCP; Python applications call ComputerUseEngine directly. Native platform drivers operate desktop apps.](docs/assets/computer-use-engine-architecture.png)

<details>
<summary><strong>Find your way around the code</strong></summary>

| Directory | What lives here |
| :--- | :--- |
| [`computer_use_engine/`](computer_use_engine) | ComputerUseEngine: observations, target resolution, and execution |
| [`os_adapter/`](os_adapter) | Native platform drivers and resources |
| [`interface_adapter/mcp/`](interface_adapter/mcp) | MCP tools, persistent Python sessions, and result delivery |
| [`computer_use_agent/`](computer_use_agent) | DeepAgent assembly, model configuration, and CLI |
| [`tests/`](tests) · [`scripts/`](scripts) | Verification, builds, and platform setup |

</details>

MCP returns text diffs by default to reduce repeated context. To discover, write, and verify reusable application methods, call `computer.document("compile")`. Operation logs are kept in `~/.computer-use/logs`.

[Build & install](docs/build-from-source.en.md) · [MCP guide](docs/mcp.en.md) · [DeepAgent guide](docs/deepagent.en.md) · [Packaging](PACKAGING.md)

## Feature tree

The feature tree covers **16 capabilities in 6 categories**. You can manage apps and windows, inspect the UI, send input, watch actions as they run, integrate an agent, and use an isolated desktop. Compare [platform support](#platform-support) across macOS, Windows and Linux.

[View the full feature tree (Chinese)](docs/backend-feature-tree.md)

```text
CUA
├─ Apps and windows
│  ├─ APP-01 Find and launch apps → list_apps() / app(selector) → App.read()
│  ├─ APP-02 List and select windows → App.read(window=...)
│  └─ APP-03 Close and reopen windows → App menus, buttons or shortcuts
├─ Observation
│  ├─ OBS-01 Query the accessibility tree → read(view="tree") / read_text()
│  ├─ OBS-02 Screenshots and coordinates → read(view="image") / watch() / point() / preview()
│  └─ OBS-03 OCR and VisualRef → read(view="both", visual="always") / VisualRef
├─ Input and actions
│  ├─ INPUT-01 Mouse input → click() / scroll() / drag() / begin_drag()
│  ├─ INPUT-02 Keyboard and focus → type_text() / paste() / press_key() / focus()
│  └─ INPUT-03 Native control actions → Element.perform_action() / open_menu()
├─ Execution visibility
│  ├─ SHOW-01 Picture-in-picture preview → window_preview() / PreviewStream
│  └─ SHOW-02 Virtual cursor → Set COMPUTER_USE_POINTER=0 to hide it.
├─ Runtime and integration
│  ├─ RUN-01 Python SDK → Computer / App / Element
│  ├─ RUN-02 MCP → computer_use / computer_use_reset
│  ├─ RUN-03 DeepAgent → computer-use-agent / ComputerUseToolkit
│  └─ RUN-04 Host plugin → No standalone package
└─ Isolated desktop (Windows only)
   └─ DESK-01 Isolated desktop session → computer-use-mcp --desktop isolated
```

### Platform support

✓ Supported　　— Unavailable

<table>
  <thead>
    <tr>
      <th>Category</th>
      <th>ID / Capability</th>
      <th>macOS</th>
      <th>Windows</th>
      <th>Linux</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td rowspan="3" align="center" valign="middle">Apps and windows</td>
      <td>APP-01 Find and launch apps</td>
      <td>✓ Find installed or running apps and launch in the background</td>
      <td>✓ List apps with windows and launch by name or ID</td>
      <td>✓ Find and launch apps via AT-SPI and Gio. Some <code>.desktop</code> launch modes are unavailable.</td>
    </tr>
    <tr>
      <td>APP-02 List and select windows</td>
      <td>✓ Select an app or window. List windows with <code>list_windows()</code>.</td>
      <td>✓ Select an app or window, including by exact title</td>
      <td>✓ Pick a window from the results of <code>App.read()</code></td>
    </tr>
    <tr>
      <td>APP-03 Close and reopen windows</td>
      <td>✓ Close windows and request a new one in the background with <code>App.reopen()</code></td>
      <td>✓ Close a window and reopen it through the app</td>
      <td>✓ Use app-provided actions or, on X11, interact with the UI</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">Observation</td>
      <td>OBS-01 Query the accessibility tree</td>
      <td>✓ Query controls, menus and paginated text via AX</td>
      <td>✓ Read controls, menus and text exposed through UIA</td>
      <td>✓ Read via AT-SPI, including on Wayland</td>
    </tr>
    <tr>
      <td>OBS-02 Screenshots and coordinates</td>
      <td>✓ Capture apps, windows or the desktop, select points and watch a fixed window</td>
      <td>✓ Capture the desktop or a window. Hidden or minimized windows may be unavailable.</td>
      <td>✓ Capture windows or the desktop and map points on X11</td>
    </tr>
    <tr>
      <td>OBS-03 OCR and VisualRef</td>
      <td>✓ Locate text regions with Vision</td>
      <td>✓ Locate text regions with system OCR</td>
      <td>— No built-in OCR. A vision model can read X11 screenshots.</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">Input and actions</td>
      <td>INPUT-01 Mouse input</td>
      <td>✓ Click, scroll or drag in one or more steps</td>
      <td>✓ Click, scroll or drag in one or more steps</td>
      <td>✓ Click, scroll and drag on X11. Hold a drag across calls, globally or in a specific window.</td>
    </tr>
    <tr>
      <td>INPUT-02 Keyboard and focus</td>
      <td>✓ Type, replace, paste, press keys and focus controls</td>
      <td>✓ Type, replace, paste, press keys and focus controls. Pasted text stays on the clipboard.</td>
      <td>✓ X11 supports keystrokes and targeted paste. Apps may expose EditableText for direct edits.</td>
    </tr>
    <tr>
      <td>INPUT-03 Native control actions</td>
      <td>✓ AX control and menu actions</td>
      <td>✓ UIA control and menu actions</td>
      <td>✓ AT-SPI actions exposed by the app, including on Wayland</td>
    </tr>
    <tr>
      <td rowspan="2" align="center" valign="middle">Execution visibility</td>
      <td>SHOW-01 Picture-in-picture preview</td>
      <td>✓ Preview a single window or combine windows from one app</td>
      <td>✓ Live preview of one window</td>
      <td>— On-demand X11 screenshots only</td>
    </tr>
    <tr>
      <td>SHOW-02 Virtual cursor</td>
      <td>✓ Show pointer, clicks and drag state</td>
      <td>✓ Show pointer and action location</td>
      <td>— Unavailable</td>
    </tr>
    <tr>
      <td rowspan="4" align="center" valign="middle">Runtime and integration</td>
      <td>RUN-01 Python SDK</td>
      <td colspan="3">✓ Use Python to interact with apps, controls or the entire desktop.</td>
    </tr>
    <tr>
      <td>RUN-02 MCP</td>
      <td colspan="3">✓ Run code in a persistent Python session and reset it as needed. Desktop actions on Linux require a graphical session.</td>
    </tr>
    <tr>
      <td>RUN-03 DeepAgent</td>
      <td colspan="3">✓ Run the reference agent or add desktop tools to an existing agent.</td>
    </tr>
    <tr>
      <td>RUN-04 Host plugin</td>
      <td colspan="3">— No standalone host plugin is available.</td>
    </tr>
    <tr>
      <td rowspan="1" align="center" valign="middle">Isolated desktop</td>
      <td>DESK-01 Isolated desktop session</td>
      <td>— Unavailable</td>
      <td>✓ Run and preview tasks in a Windows child session</td>
      <td>— Unavailable</td>
    </tr>
  </tbody>
</table>

## Benchmark

You can use openJiuwen CUA with the model of your choice. Each result reflects the full agent setup, including the model and the tools available to it.

### OS-Omni v1

OS-Omni v1 has 300 tasks in total, with 48 on each of six platforms and 12 cross-device workflows. The table shows four selected models and the human reference from the [official leaderboard](https://os-copilot.github.io/OS-Omni-Home/#leaderboard). The last row shows our own results.

| Agent / Model | Average | Windows | Linux | macOS | iOS | Android | Web | Cross-device |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Opus 5.5 | 68.5% | 62.5% | 85.4% | 54.2% | 41.7% | 81.3% | 70.8% | 83.3% |
| GPT-6-Astra | 66.1% | 66.7% | 89.6% | 50.0% | 33.3% | 77.1% | 87.5% | 58.3% |
| Gemini 4 | 58.6% | 58.3% | 95.8% | 39.6% | 18.8% | 66.7% | 81.3% | 50.0% |
| DeepSeek V4.1 Flash | 30.4% | 22.9% | 62.5% | 16.7% | 12.5% | 41.7% | 22.9% | 33.3% |
| Human Performance | 77.3% | 78.4% | 74.6% | 79.8% | 75.2% | 72.6% | 76.9% | 83.3% |
| **openJiuwen CUA w/ DeepSeek v4.1 Flash 1017** | — | **83.3%**<br>40/48 | **87.5%**<br>42/48 | **64.6%**<br>31/48 | **41.7%**<br>20/48 | Coming Soon | **81.3%**<br>39/48 | Coming Soon |

In a separate macOS evaluation, openJiuwen CUA with Qwen4-35B-A3B completed **32/48 tasks (66.67%)** after RSI optimization.

### OSWorld v1.0 · OSWorld-Verified

The paper reports **93.5%** for the full agent system built with **openJiuwen agent-core and Claude Opus 5**. It ran 361 tasks on Ubuntu with a limit of 100 GUI actions per task. The evaluator awards partial credit, giving a total of **337.71 out of 361 points**. [Experimental setup and results](https://arxiv.org/html/2611.36988#S5)

## Contributing

Issues and pull requests are welcome. Before submitting, please make sure that:

1. Native driver changes come with instructions that build cleanly on a local machine.
2. Engine-layer changes introduce no dependency on any agent framework.
3. New behavior is covered by unit tests or a reproducible probe script.
4. Changes to features or platform support are reflected in both READMEs and the [detailed feature tree](docs/backend-feature-tree.md).

See [AGENTS.md](AGENTS.md) for project guidelines.

## License

This project is licensed under [Apache License 2.0](LICENSE).

This product serves solely as a workflow orchestration tool and does not embed any AI model capabilities. When users integrate AI models for specific business scenarios, they shall bear full responsibility for compliance obligations under the EU AI Act and other relevant regulatory frameworks.
