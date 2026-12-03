# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check actual input on an original WPF row using a controlled public UI Automation provider."""

import argparse
import asyncio
import json
import os
import re
import struct
import subprocess
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from computer_use import Computer, ComputerUseError
from intent_execution_workflow import published_window, read_state


def cancel_entered_selection(computer, row, output, evidence):
    connection = computer._controller.port.connection
    write = connection._write

    def send(frame):
        write(frame)
        if frame.get("method") == "execute":
            pending = connection._pending
            loop = asyncio.get_running_loop()

            def once_entered():
                if connection._pending is not pending:
                    return
                if (output / "entered-select").exists():
                    connection._cancel_pending(pending)
                else:
                    loop.call_later(0.01, once_entered)

            loop.call_soon(once_entered)

    with patch.object(connection, "_write", send):
        try:
            row.click()
        except ComputerUseError as exc:
            evidence.update(code=exc.code, effect=exc.effect, detail=str(exc))
        else:
            raise AssertionError("synchronous Select returned before its cancellation")
    actual = read_state(output, lambda state: state["forms"] > 0, timeout=10)
    assert (evidence["code"], evidence["effect"]) == ("execution_unknown", "possible"), evidence
    assert (actual["semanticEntries"], actual["selections"], actual["forms"]) == (1, 1, 1)
    assert actual["childActions"] == actual["downs"] == actual["ups"] == 0


def run_form(computer, app, row, output, case, title, evidence):
    port = computer._controller.port
    execute = port.execute
    attempts = []
    evidence["rowAttempts"] = attempts

    async def after_selection(operation, step, command, timeout_ms):
        attempt = {"family": command.primitive.click.route_family, "unit": command.primitive.unit}
        attempts.append(attempt)
        if case == "withdrawn" and len(attempts) == 1:
            assert attempt["unit"] == "native_action", attempts
            (output / "withdraw").touch()
            await asyncio.to_thread(read_state, output, lambda state: state["withdrawn"])
        receipt = await execute(operation, step, command, timeout_ms)
        attempt.update(dispatch=receipt.dispatch.value, retry=receipt.retry_reason)
        return receipt

    with patch.object(port, "execute", after_selection):
        click = row.click()
    evidence["rowStatus"] = click.status
    opened = read_state(output, lambda state: state["forms"] > 0)
    assert (opened["selections"], opened["childActions"], opened["forms"]) == (1, 0, 1), opened
    if case == "withdrawn":
        assert [a["dispatch"] for a in attempts] == ["notDispatched", "dispatched"], attempts
        assert (opened["downs"], opened["ups"], opened["semanticEntries"]) == (1, 1, 0)
    else:
        assert len(attempts) == 1 and opened["semanticEntries"] == 1
    discovery = str(app.read().text)
    evidence["formDiscovery"] = discovery
    headers = re.findall(r'^Window (\d+): "' + re.escape(title + " details") + r'" \(parent=',
                         discovery, re.MULTILINE)
    assert len(headers) == 1, discovery
    form = int(headers[0])
    view = str(app.read(window=form).text)
    refs = re.findall(r"^[ \t]*(\d+) [^\n]+? Submit original form(?:,|$)", view, re.MULTILINE)
    if len(refs) != 1:
        raise AssertionError(view)
    evidence["submitStatus"] = app.element(int(refs[0])).click().status
    final = read_state(output, lambda state: state["submissions"] > 0)
    assert (final["selections"], final["childActions"], final["forms"], final["submissions"]) == (1, 0, 1, 1)


def run(output, case):
    output.mkdir(parents=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    program = output / "WindowsElementGeometryProbe.exe"
    source = Path(__file__).with_name("fixtures") / f"{program.stem}.cs"
    libraries = [
        "System.Xaml", "System.Web.Extensions", "WPF/WindowsBase", "WPF/PresentationCore", "WPF/PresentationFramework",
        "WPF/UIAutomationProvider", "WPF/UIAutomationTypes",
    ]
    subprocess.run(
        [framework / "csc.exe", "/nologo", "/target:winexe", f"/out:{program}",
         *(f"/reference:{framework / (item + '.dll')}" for item in libraries), source],
        check=True, timeout=15,
    )
    title = "Element geometry " + uuid.uuid4().hex
    process = subprocess.Popen([program, output, title, case])
    evidence = {"case": case}

    def record(phase):
        evidence["phase"] = phase
        (output / "result.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")

    try:
        record("await owned window")
        read_state(output, lambda state: state["mode"] == "normal", timeout=15)
        with Computer(allow_global_input=True) as computer:
            app = computer.app(program.stem)
            record("obtain original row before provider change")
            view = str(app.read().text)
            evidence["view"] = view
            assert title in view, view
            (ref,) = re.findall(r"^[ \t]*(\d+) [^\n]*? Original row(?:,|$)", view, re.MULTILINE)
            row = app.element(int(ref))
            (output / "arm").touch()
            evidence["armed"] = read_state(output, lambda state: state["mode"] == case)
            if case == "blocked":
                record("interrupt a provider that has entered the requested Select")
                cancel_entered_selection(computer, row, output, evidence)
                record("verified")
                return
            if case == "pixel":
                window = published_window(view, title)
                image = app.read(window=window, view="image")
                width, height = struct.unpack(">II", image.screenshot[16:24])
                pixel = (width // 2, round(height * 0.55))
                point = app.point(pixel, window=window)
                evidence["imagePoint"] = pixel
                result = app.click(at=point, force_pointer=True)
                evidence["status"] = result.status
                evidence["impact"] = json.loads(json.dumps(result.impact, default=dict))
                read_state(output, lambda state: state["childActions"] > 0)
                time.sleep(0.65)  # Count the form that would open 450 ms after an accidental row selection.
                actual = read_state(output, lambda _: True)
                assert (actual["childActions"], actual["downs"], actual["ups"], actual["selections"],
                        actual["forms"], actual["submissions"]) == (1, 0, 0, 0, 0, 0), actual
                record("verified")
                return
            if case in ("withdrawn", "delayed"):
                record("click original row and submit delayed form")
                run_form(computer, app, row, output, case, title, evidence)
                record("verified")
                return
            record("click bound row")
            result = row.click()
            evidence["status"] = result.status
            evidence["impact"] = json.loads(json.dumps(result.impact, default=dict))
            record("verify dispatched input and independent receiver")
            actual = read_state(output, lambda state: state["ups"] >= 1 or state["childActions"] > 0)
            assert (actual["downs"], actual["ups"], actual["childActions"]) == (1, 1, 0), actual
            if case == "offscreen":
                assert actual["reveals"] == 1 and actual["revealed"], actual
            else:
                assert actual["reveals"] == 0
            if case == "bounds":
                assert actual["pointReads"] > evidence["armed"]["pointReads"], actual
            record("verified")
    except Exception as exc:
        evidence["error"] = str(exc)
        raise
    finally:
        if (output / "state.json").exists():
            evidence["actual"] = read_state(output, lambda _: True)
        record(evidence["phase"])
        (output / "stop").touch()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("case", choices=["nested", "bounds", "offscreen", "withdrawn", "delayed", "pixel", "blocked"])
    args = parser.parse_args()
    run(args.output.resolve(), args.case)
