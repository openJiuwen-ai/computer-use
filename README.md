# <img src="docs/assets/readme/logo.webp" width="46" height="46" alt=""> openJiuwen Computer&nbsp;Use

Give your agent a Python interface to desktop apps on **macOS, Windows and Linux**. It can find a control by name, click a point on a canvas, and read the window again to check what changed.

English · [简体中文](README_CN.md) | [Quick start](#quick-start) · [Introduction](#introduction) · [Three ways to connect](#three-ways-to-connect) · [Benchmarks](#benchmarks)

## Quick start

Sign in and unlock the desktop you want to operate. Give this prompt to an agent that can install software and configure MCP.

```text
Install the MCP package
openjiuwen-computeruse[mcp]==0.1.0b1
and connect computer-use-mcp to this agent
over stdio, then use computer_use to list
the apps running on this computer.
```

Look for an app you already have open in the result. That is your first desktop observation. [Manual MCP setup](#mcp) · [Platforms and permissions](#platforms-and-permissions)

## Introduction

The model chooses the next action. Computer Use binds that action to a window. The agent can inspect controls and pixels in the same observation, use an element reference or an image coordinate to select a target, and read the result.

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

In this example the user wants two independent edits in the same window. The SDK can share the final observation while each input runs immediately and returns its own receipt.

```python
with app.batch() as group:
    app.element(531).type_text("release", replace=True)
    app.element(532).type_text("png", replace=True)

last = group.last_result
print(last.status, last.observation_status)
```

You can use the original control numbers inside the block as shown, or bind the two elements first. Read whenever the next step depends on the result. Reading `group.last_result` inside the block also finishes a pending read. A later failure leaves earlier writes in place. Check the original target before retrying any input that may have reached it.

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

## Three ways to connect

| What you already have | Use | First result to check |
| --- | --- | --- |
| An agent that accepts MCP tools | [Computer Use engine over MCP](#mcp) | Ask your agent to list the apps running on your computer |
| A task you want to give to a ready-made agent | [Computer Use DeepAgent](#computer-use-deepagent) | Ask it to read the value displayed in Calculator |
| An agent that already executes Python | [Python SDK](#python-sdk) | Read the desktop using your existing code runner |

### MCP

Install the pre-release used in these examples into a Python virtual environment on the target computer. [Release on PyPI](https://pypi.org/project/openjiuwen-computeruse/0.1.0b1/)

```sh
python -m pip install "openjiuwen-computeruse[mcp]==0.1.0b1"
```

For a client that uses `mcpServers`, set `command` to the absolute path of the installed executable. Find it with `command -v computer-use-mcp` on macOS or Linux, or `(Get-Command computer-use-mcp).Source` in Windows PowerShell.

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use-mcp",
      "args": [],
      "env": { "PYTHONSAFEPATH": "1" }
    }
  }
}
```

Reconnect the client and ask the agent to list running apps with `computer_use`. The tool accepts Python and retains variables between calls in the same session. [MCP client configuration](docs/mcp.en.md#3-connect-your-agent)

### Computer Use DeepAgent

```sh
python -m pip install "openjiuwen-computeruse[agent]==0.1.0b1"
computer-use-agent --init-config
```

Enter the provider, API base URL, key and model name in the generated configuration file. Choose a model that supports tools and image input. Open Calculator and give the agent a task you can check at a glance.

```sh
computer-use-agent "Read the open Calculator window and tell me the value on its display."
```

An openJiuwen application can also submit tasks with `invoke()`, `stream()` or `Runner`. [DeepAgent integration guide](docs/deepagent.en.md)

### Python SDK

Install the SDK in the Python environment your agent already uses. Run its code tool in a signed-in graphical session on the target computer.

```sh
python -m pip install "openjiuwen-computeruse==0.1.0b1"
```

```python
from computer_use import Computer

with Computer() as computer:
    for app in computer.list_apps():
        if app.is_running:
            print(app.display_name)
```

[SDK interfaces and parameters](computer_use_engine/__init__.pyi) · [Window-directed dragging and visual feedback](docs/mcp.en.md#dragging-with-visual-feedback)

### Platforms and permissions

The SDK and MCP support standard CPython 3.11–3.15. DeepAgent supports 3.11–3.13. Run `computer-use-permissions` in the installation environment to check desktop access.

<details>
<summary>Requirements for macOS, Windows and Linux</summary>

| Platform | Requirements |
| --- | --- |
| macOS | macOS 14+ on Apple silicon or Intel. Grant **Jiuwen CUA** Accessibility access in Privacy & Security. Screenshots also need Screen Recording permission. Run `computer-use-permissions --request` to open the permission guide. |
| Windows | Windows 10 version 1903 or later, or Windows 11, on x64, with .NET Framework 4.8 or 4.8.1. |
| Linux | A glibc desktop on x86_64 or ARM64, with system Python 3.11+, PyGObject, AT-SPI 2, session D-Bus, and the X11 and xkbcommon libraries. Screenshots and simulated input use X11. On Wayland, the SDK can read the accessibility tree and invoke actions exposed by the app. |

Choose a wheel that matches your platform, architecture and glibc version where applicable. Debian 13’s AT-SPI has been verified. The version shipped with Debian 12 can time out during app enumeration. [Dependencies and source builds](docs/build-from-source.en.md)

</details>

<details>
<summary>Project structure, development and contributing</summary>

| Component | Role in an operation |
| --- | --- |
| [DeepAgent](computer_use_agent/agent.py) · [Toolkit](computer_use_agent/toolkit.py) · [CLI](computer_use_agent/cli/main.py) | Manage model calls, conversations and task planning. |
| [MCP server](interface_adapter/mcp/server.py) | Run Python over stdio and retain session variables. Compatible hosts can also [display the live window](docs/mcp.en.md#embed-the-live-window-preview-in-an-mcp-apps-host). |
| [Python engine](computer_use_engine/) | Track targets, observations, input and receipts. Per-call JSONL logs are written to `~/.computer-use/logs`. |
| [Platform drivers](os_adapter/) · [Setup commands](scripts/native.py) | Deliver SDK operations through each platform’s native windows and input mechanisms. |

Issues and pull requests are welcome. Include local build instructions for native driver changes, keep the engine independent of agent frameworks, and cover new behavior with unit tests or a reproducible probe. [Development and packaging](PACKAGING.md)

</details>

## Benchmarks

### OS-Omni v1

The project evaluated **Jiuwen CUA + DeepSeek V4.1 Flash** on 48 tasks per desktop platform. The system completed **98 of 144 tasks (68.1%)**. Each cell below represents one task. Dark cells count completed tasks.

<img src="docs/assets/readme/os-omni-tasks.webp" width="620" alt="macOS completed 31 of 48 tasks, Windows 25 of 48, and Linux 42 of 48.">

| Platform | Completed / total | Completion rate |
| --- | ---: | ---: |
| macOS | 31 / 48 | 64.6% |
| Windows | 25 / 48 | 52.1% |
| Linux | 42 / 48 | 87.5% |

The project’s macOS run allowed accessibility-tree and terminal access. One of its 31 completed tasks wrote directly to the application database. The official OS-Omni model results use a screenshot protocol. [OS-Omni tasks and evaluation protocol](https://os-copilot.github.io/OS-Omni-Home/)

### OSWorld v1.0 · OSWorld-Verified

The paper reports **93.5%** for the full agent system built with **openJiuwen agent-core and Claude Opus 5**. It ran 361 tasks on Ubuntu with a limit of 100 GUI actions per task. The evaluator awards partial credit, giving a total of **337.71 out of 361 points**. [Experimental setup and results](https://arxiv.org/html/2611.36988#S5)

---

[GitHub](https://github.com/openJiuwen-ai/computer-use) · [GitCode](https://gitcode.com/openJiuwen/computer-use) · [PyPI](https://pypi.org/project/openjiuwen-computeruse/) · [Apache 2.0 license](LICENSE) · [Open-source software notices](OPEN_SOURCE_SOFTWARE_NOTICE.md)

Computer Use provides workflow orchestration only. Users supply their chosen AI models and bear full responsibility for compliance with the EU AI Act and other applicable rules when using models in specific business contexts.
