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

**Act.** Click, type, scroll, and drag through `Computer → App → Element`. On macOS, App / Element operations prefer background or directed input to reduce foreground interference.

**Check.** Keep the action receipt, then read the interface again. Input being dispatched and a task being complete are different things.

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
| Typing and microphone input on macOS | **Jiuwen CUA** | [Start the floating panel](#jiuwen-cua-floating-panel-macos-13) |
| Text tasks, streaming audio and images | **Qwen Omni Realtime** | [Window observation and desktop tools (中文)](docs/realtime.md) |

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

### Jiuwen CUA floating panel (macOS 13+)

The panel, one-shot text entry and `computer-use-agent` share ComputerUseAgent, the openJiuwen Harness, model configuration and MCP tools. Type or dictate in Mandarin on device. Install the Xcode command line tools and use Python 3.11–3.13. Skip initialization if you already have an Agent configuration.

```zsh
uv sync --python 3.12 --no-dev --extra agent
uv run --no-sync computer-use-build
uv run --no-sync computer-use-agent --init-config
```

Configure the model in `~/.computer-use/agent/config.json` and choose one entry point.

```zsh
uv run --no-sync jiuwen-cua --desktop --config ~/.computer-use/agent/config.json
uv run --no-sync jiuwen-cua --case studio --text '预览作品'
```

The panel builds and signs locally on first use. Grant Accessibility and Screen Recording to the driver when prompted. Dictation also requires Microphone and Speech Recognition. Typing also works without offline dictation.

**Check the mode label at the top.** Desktop, demo and single-window launches start in 普通模式 (standard). `--realtime` starts in 实时模式 (realtime). Click the label when idle with the mic off. The label changes only after the backend confirms the switch. Each mode keeps its own draft. Switching never sends a draft, shares a window or turns on the mic. Install both extras and configure both providers to switch in either direction.

**Continuous voice is enabled by default.** Click the mic to start. Standard mode sends the final on-device Mandarin transcript after a pause of about 1.2 seconds. Realtime mode sends raw audio to Omni after local speech detection.

- Listening continues throughout execution. Each complete phrase adds to the current task. In-flight actions can finish. After the result appears, you have five seconds to start a follow-up and can finish speaking after the deadline. Each new result starts a fresh five-second window. Otherwise the mic turns off. Typed tasks start with the mic off.
- Muting stops capture. Already submitted input can still take effect. The panel has no speaker identification or dedicated spoken stop command. **Press Esc or click Stop to request cancellation immediately.** Check the effects of dispatched actions before retrying.
- For one-shot dictation in standard mode, disable 连续语音. Click ✓ to keep the draft or ↑ to send it. Both turn the mic off. Editing a draft leaves the current task running.

**Launch options**

- `--desktop` uses the standard cross-application desktop tools, script execution and configured permissions. Use a trusted model service. Set `"allow_global_input": false` to disable global input.
- `--case studio` opens the poster demo. The default car catalogue downloads and verifies [Vega vehicle data](https://github.com/vega/vega-datasets/blob/main/data/cars.json) on first use. `--window APP TITLE` binds one visible window. Both restricted modes use local MCP with global input disabled and accept only unique, observed button names.
- `--text` runs one task without opening the panel. You can also run `./"Jiuwen CUA Live.command" --desktop`. Use `computer-use-agent` for the general Windows and Linux CLI.
- Pass `--config` to reuse the CLI JSON. For Model Studio, set `model` to `qwen4-35b-a3b`, configure your regional OpenAI-compatible `api_base` and supply `API_KEY` via the environment. Keep credentials out of the repository. The legacy `QWEN_BASE_URL` and `QWEN_API_KEY` pair accepts loopback endpoints only.

In the default mode, raw audio stays local. Instructions, conversation history and tool observations, potentially including screenshots, go to the model provider. The panel and one-shot entry default to `continuous_observation`. You can set it explicitly in the Agent configuration. Local preview changes are hints. SDK reads still verify effects and work without a preview. Streaming shows progress while tool dispatch waits for a complete call.

#### Optional realtime audio and video

To send speech directly to the model, set `DASHSCOPE_WORKSPACE_ID` and `DASHSCOPE_API_KEY` for the same workspace. Use the existing panel without changing your ordinary Agent configuration.

```sh
uv sync --python 3.12 --no-dev --extra agent --extra realtime
uv run --no-sync jiuwen-cua --realtime
```

Realtime starts in observe-only mode with no window shared. If you share a window, selected frames are sent during the task. Desktop execution uses the same ComputerUseAgent and Harness. Window selection limits capture only.

Follow-up audio uses the same realtime connection and may incur model charges. Nearby speech may become task input. Demo and `--window` launches only allow observation in realtime mode. Switching from a `--realtime` launch to standard mode uses the default Agent settings and built-in MCP with global input disabled. [Setup and tests (中文)](docs/realtime.md)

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
│  ├─ OBS-02 Screenshots and coordinates → read(view="image") / point() / preview()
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
      <td>✓ Capture apps, windows or the desktop and select points</td>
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

You can use Jiuwen CUA with the model of your choice. Each result reflects the full agent setup, including the model and the tools available to it.

### OS-Omni v1

OS-Omni v1 has 300 tasks in total, with 48 on each of six platforms and 12 cross-device workflows. The table shows four selected models and the human reference from the [official leaderboard](https://os-copilot.github.io/OS-Omni-Home/#leaderboard). The last row shows our own results.

| Agent / Model | Average | Windows | Linux | macOS | iOS | Android | Web | Cross-device |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Opus 5.5 | 68.5% | 62.5% | 85.4% | 54.2% | 41.7% | 81.3% | 70.8% | 83.3% |
| GPT-6-Astra | 66.1% | 66.7% | 89.6% | 50.0% | 33.3% | 77.1% | 87.5% | 58.3% |
| Gemini 4 | 58.6% | 58.3% | 95.8% | 39.6% | 18.8% | 66.7% | 81.3% | 50.0% |
| DeepSeek V4.1 Flash | 30.4% | 22.9% | 62.5% | 16.7% | 12.5% | 41.7% | 22.9% | 33.3% |
| Human Performance | 77.3% | 78.4% | 74.6% | 79.8% | 75.2% | 72.6% | 76.9% | 83.3% |
| **Jiuwen CUA w/ DeepSeek v4.1 Flash 1017** | — | **83.3%**<br>40/48 | **87.5%**<br>42/48 | **64.6%**<br>31/48 | **41.7%**<br>20/48 | Coming Soon | **81.3%**<br>39/48 | Coming Soon |

In a separate macOS evaluation, Jiuwen CUA with Qwen4-35B-A3B completed **32/48 tasks (66.67%)** after RSI optimization.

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
