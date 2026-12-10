---
name: compile-app
description: Find and call published desktop methods. When asked to save or revise a procedure, write a Python App method, verify its real effect, and publish it for other computer-use sessions.
---

# Compile an application method

During an ordinary desktop task, look for a relevant published method and use it if it fits. If the library has no match, complete the task with the SDK. Start the editing, verification and publication steps only when the user asks to save, compile or revise a procedure.

## Find and use a published method

The library is on the SDK/MCP machine under `$COMPUTER_USE_EXPERIENCE_DIR` (default `~/.computer-use/experiences`). Look under `macos`, `windows` or `linux`. Each app's `active.json` gives its stable identifier, class, method signatures and active revision. Read only the relevant card. An MCP host can also read `computer-use://experience/catalog{?text}` with the named app as `text`.

In MCP, the existing `computer` loads the active class by stable application identifier. If the card lists `calculate_add(x, y)` for `com.apple.calculator`, call `computer.app("com.apple.calculator").calculate_add(17, 25)`.

In a plain SDK session, or when keeping an already selected document or window, get the class from the library:

```python
from computer_use.compile import ExperienceLibrary

library = ExperienceLibrary()
print(library.mentioned("Calculator"))  # public signatures for a named app
app_id = "com.apple.calculator"
Calculator = library(app_id)
if Calculator is not None:
    app = Calculator.from_app(computer.app(app_id))  # pass your selected App here if you already have one
    print(app.calculate_add(17, 25))                 # when this signature is published
```

## Edit the application class

When the user asks to compile or update a demonstrated procedure, reuse its successful operations and observable outcome. Find the stable app identifier in its card or in `computer.list_apps()`. Use the Python environment that provides the SDK. The host and the verifier share the configured experience directory. In a host shell run the commands below. Inside the `computer_use` Python tool, run each command **in the current worker** by calling `main(argv)` as shown below. The worker owns the driver lifetime pipe, input policy and receipts; a nested shell or Python process does not inherit that session.

```sh
python -m computer_use.compile path com.apple.calculator
```

Read the returned `<platform>/<app-id>/experience.py` and edit it with your file tools. The path is stable. On first use the command seeds it from the published class or creates an empty App subclass. Preserve other methods. Ordinary edits stay local until publication. In an Agent with a Python tool:

```python
import json
from pathlib import Path
from computer_use.compile.__main__ import main

app_id = "com.apple.calculator"
source = Path(main(["path", app_id]))
print(source.read_text(encoding="utf-8"))
```

Expose the requested operations as synchronous instance methods with business inputs and a short docstring. Give implementation helpers private names. Use `self.read()` to establish a new handle's window scope before its first lookup. Locate fixed controls with `self.element(name)` or a semantic path using stable names, roles or identifiers from the demonstration. Build the changing part of an option path from the method argument and confirm the selection through the receiving field. Resolve window references in each session. For documents or multiple instances, retain the selected handle and identify the intended document before writing.

## Verify and publish

Write a small ordinary Python check file. Its `check(app, result, args)` receives the base SDK App and the candidate's return. Read the actual business outcome independently and assert it against the request. For example, given a Calculator display with the following verified accessibility path:

```python
from unicodedata import category


def check(app, result, args):
    app.read()
    field = app.element([{"role": "scrollArea", "identifier": "StandardInputView"}, {"role": "staticText"}], fresh=True)
    text = "".join(c for c in field.read_text().text if category(c) != "Cf").strip()
    text = text.replace(",", "").replace("−", "-")
    if text.startswith("(-") and text.endswith(")"):
        text = text[1:-1]
    shown = int(text)
    assert shown == result == args["x"] + args["y"]
    return shown
```

For a file result pass `--output FILE`. The verifier reads it after execution and supplies its bytes to `check(app, result, args, *, output)`. For an instance-specific task the check file can also define `select_app(computer)` returning the exact base App from that fresh session. Both the method and the check use that selection.

```sh
python -m computer_use.compile verify com.apple.calculator calculate_add --args '{"x":17,"y":25}' --check check_add.py
python -m computer_use.compile publish com.apple.calculator VERIFIED_SHA256 --alias 计算器
```

In a Python tool, use the same in-process command for verification and publication:

```python
proof = json.loads(main(["verify", app_id, "calculate_add", "--args", json.dumps({"x": 17, "y": 25}),
                         "--check", str(check_file)]))
print(proof)
# After verifying the affected methods and input variations:
print(main(["publish", app_id, proof["revision"], "--alias", "计算器"]))
```

Verify input variations that exercise different states and all methods affected by the edit. Use the returned revision for publication. Include the actual display name with `--alias` when users refer to the app by a different name. Check the requested UI state or saved content even when input was dispatched. For operations with irreversible effects, use an authorized example or isolated fixture.

If the check failed after the method returned, correct the check and repeat the same command. The verifier rechecks the recorded result for that source, method and inputs across processes. For an interrupted execution or an unrestorable result, inspect the target first. `--rerun` starts another execution. Publication activates verified bytes without operating the desktop. Concurrent publication reports the active source to merge. To restore a previous published version, use `rollback APP REVISION`.

Start a new session, discover the active method, and call it with different inputs. Inspect the business outcome. MCP records the app, method, revision and status in `_meta["computer-use"]["experienceCalls"]`.
