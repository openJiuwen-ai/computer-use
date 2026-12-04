# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit compilation and Agent-side selection of published revisions."""

import json
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic
from uuid import uuid4

from . import calc, calculator, source_evidence, workflow
from .artifact import canonical, fingerprint
from .history import CompileHistory
from .library import Library
from .worker import script

logger = logging.getLogger(__name__)


@dataclass
class SourceTask:
    id: str
    conversation_id: str | None
    query: str
    calls: list
    answer: str = ""
    offered: list | None = None
    can_compile: bool = False
    unconfirmed: set = field(default_factory=set)


class Compiler:
    def __init__(self, root: Path, run_code, emit):
        self.library = Library(root)
        self.library.recover_publications()
        self._run_code = run_code
        self._emit = emit
        self.history = CompileHistory(root)
        self.turn = ContextVar("computer_use_compile_turn", default=None)

    @property
    def last_task_id(self):
        latest = self.history.latest()
        return latest["id"] if latest else None

    @staticmethod
    def begin(task_id, conversation_id, query):
        return SourceTask(task_id or uuid4().hex, conversation_id, query[:4096], [])

    @staticmethod
    def record(source, arguments, data):
        raw = data.get("mcp_result")
        progress = data.get("execution_progress")
        if not isinstance(raw, dict):
            return
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                arguments = {"code": arguments}
        source.calls.append(
            {
                "code": str(arguments.get("code", "")) if isinstance(arguments, dict) else "",
                "progress": progress if isinstance(progress, dict) else {},
                "content": source_evidence.delivered_text(raw),
                **source_evidence.observation_metadata(raw),
                "is_error": raw.get("isError", False),
            }
        )

    def finish(self, source, result):
        if not source.calls or not isinstance(result, dict) or result.get("result_type") != "answer":
            return
        if not any(not call["is_error"] for call in source.calls):
            return
        answer = result.get("output")
        if not isinstance(answer, str) or not answer.strip():
            return
        source.answer = answer[:2400]
        self.history.record(source)
        self._emit("compile_source", {"task_id": source.id, "conversation_id": source.conversation_id})

    def catalog(self, *, query=None, include_drafts=False, preferred=None):
        entries = []
        for program_id, current in self.library.catalog_records():
            try:
                metadata = current.get("catalog")
                if metadata is None:
                    artifact = self.library.lookup(program_id, current["version"])
                    if artifact is None:
                        continue
                    metadata = self.library.method_info(artifact)
                entries.append({**_catalog_entry(program_id, metadata), "version": current["version"]})
            except (OSError, KeyError, TypeError, ValueError, SyntaxError):
                logger.warning("Published Compile revision %s is unavailable", program_id, exc_info=True)
        if include_drafts:
            for draft_id, check in self.library.draft_records():
                try:
                    metadata = check.get("catalog")
                    if metadata is None:
                        candidate = self.library.lookup_draft(draft_id)
                        if candidate is None:
                            continue
                        metadata = self.library.method_info(candidate[0])
                    entries.append(_catalog_entry(draft_id, metadata, draft=True))
                except (OSError, KeyError, TypeError, ValueError, SyntaxError):
                    logger.warning("Compile draft %s is unavailable", draft_id, exc_info=True)
        if query is None:
            return entries or None
        return _matching_entries(entries, query, preferred)

    def latest_source(self, task_id=None, conversation_id=None):
        stored = self.history.latest(task_id=task_id, conversation_id=conversation_id)
        return SourceTask(**stored) if stored else None

    def _revision(self, program_id, instruction, conversation_id):
        discussion = self.history.discussion(conversation_id) if conversation_id else None
        version = (discussion or {}).get("version") if (discussion or {}).get("program_id") == program_id else None
        draft = self.library.lookup_draft(program_id)
        artifact = draft[0] if draft else self.library.lookup(program_id, version)
        if artifact is None:
            raise ValueError("No matching method revision to edit")
        source = json.loads((artifact.path / "source.json").read_text(encoding="utf-8"))
        proposal_path = artifact.path / "proposal.json"
        if proposal_path.is_file():
            previous = json.loads(proposal_path.read_text(encoding="utf-8"))
        else:
            previous = {**self.library.method_info(artifact), "code": artifact.source.decode()}
        revision = {
            "id": artifact.definition["id"],
            "version": artifact.definition["version"],
            "instruction": instruction,
            "previous": previous,
        }
        if draft is not None:
            base = source.get("revision", {})
            revision["published_version"] = base.get("published_version", base.get("version"))
        return source, revision

    async def compile_task(
        self, model, task_id=None, *, conversation_id=None, parameters=None, program_id=None, instruction=None
    ):
        revision = None
        if program_id:
            if not isinstance(instruction, str) or not instruction.strip():
                raise ValueError("Specify the change requested for this method revision")
            evidence, revision = self._revision(program_id, instruction, conversation_id)
            if "calls" not in evidence:
                original = self.latest_source(evidence["task_id"])
                if original is None:
                    raise ValueError("The original task recording is needed to revise this profile")
                evidence = _evidence(original)
            evidence = {**evidence, "revision": revision}
        else:
            source = self.latest_source(task_id, conversation_id)
            if source is None:
                raise ValueError("No completed desktop task was found for Compile")
            evidence = _evidence(source)
            if instruction:
                evidence["instruction"] = instruction
        started = monotonic()
        if parameters is None:
            known = calculator.proposal(evidence, revision=revision)
            if known is not None:
                return await self._function_draft(model, evidence, known, started)
            try:
                record = source_evidence.for_model(evidence)
                candidate = await _infer(model, evidence, record=record)
            except Exception as error:  # noqa: BLE001 - preserve the completed source when the model is unavailable
                return await self._function_draft(model, evidence, None, started, str(error))
            if "function" in candidate:
                return await self._function_draft(model, evidence, candidate["function"], started, record=record)
            if "unsupported" in candidate:
                return await self._function_draft(model, evidence, None, started, str(candidate["unsupported"]))
            if "calc" not in candidate and set(candidate) != set(calc.PARAMETERS):
                return await self._function_draft(
                    model, evidence, None, started, "The model did not provide a reusable function"
                )
            try:
                parameters = calc.normalize_parameters(candidate.get("calc", candidate))
            except (ValueError, TypeError) as error:
                return await self._function_draft(model, evidence, None, started, str(error))
        else:
            parameters = calc.normalize_parameters(parameters)
        if revision:
            raise ValueError("Revising a method requires a function proposal for that method")
        task_id = evidence["task_id"]
        draft = self.library.draft(task_id, parameters)
        self._emit("compile_draft", {"task_id": task_id, "program": draft.definition, "path": str(draft.path)})
        output = await self._run_code("Validate Compile revision", script("check", draft, parameters))
        report = output.data.get("mcp_result", {}).get("structuredContent")
        if not output.success or not isinstance(report, dict):
            raise RuntimeError(f"Compile validation interrupted. Draft: {draft.path}. {output.data['content'][-500:]}")
        try:
            return self._publish(task_id, draft, report, started)
        except (ValueError, KeyError, TypeError) as error:
            case = next(
                (case for case in reversed(report.get("cases", ())) if case.get("detail")), report.get("source")
            )
            detail = (case or {}).get("detail", report.get("detail", ""))
            raise ValueError(f"{error}. Draft: {draft.path}. {detail[:500]}") from error

    async def _function_draft(self, model, evidence, proposal, started, reason=None, *, record=None):
        path = self.library.record_source(evidence)
        task_id = evidence["task_id"]
        read_only = not any(workflow.had_input(call) for call in evidence["calls"])
        result = {"status": "draft", "path": str(path), "task_id": task_id}
        for attempt in range(2):
            regression_cases = None
            if proposal is None:
                break
            (path / "proposal.json").write_text(canonical(proposal) + "\n", encoding="utf-8")
            try:
                if record is None:
                    record = source_evidence.for_model(evidence)
                ids = proposal.get("source_execution_ids", []) if isinstance(proposal, dict) else []
                draft, metadata, examples = self.library.function_draft(
                    path, proposal, read_only=read_only, choice_paths=source_evidence.selected_choices(record, ids)
                )
                revision = evidence.get("revision")
                if revision and draft.definition["id"] != revision["id"]:
                    raise ValueError("A revision must retain the selected application's method identity")
                result.update(method=metadata["method"], module=str(path / "program.py"))
                workflow.check_history(metadata, examples, evidence, proposal["source_execution_ids"])
                if revision and revision["id"] == "calculator.calculate":
                    regression_cases = await calculator.check_revision(draft, metadata, proposal)
            except (ValueError, TypeError, KeyError, SyntaxError) as error:
                reason = str(error)
                if attempt == 0:
                    try:
                        revised = await _infer(
                            model, evidence, repair={"function": proposal, "error": reason}, record=record
                        )
                    except Exception as retry_error:  # noqa: BLE001 - keep the candidate and both diagnostics
                        reason += f"\nRevision request failed: {retry_error}"
                        break
                    proposal = revised.get("function")
                continue

            report = {
                "definition": draft.definition,
                "source": {"status": "succeeded", "evidence_sha256": fingerprint(evidence)},
                "cases": [],
            }
            if regression_cases is not None:
                report["source"]["regression_cases"] = regression_cases
            if metadata["read_only"]:
                parameters = {**examples, workflow.SCOPE: draft.definition["id"]}
                run = await self._execute(draft, draft.parameters(parameters), "Validate compiled function")
                if run["status"] == "succeeded" and run["effect"] == "none":
                    report["cases"].append({**run, "case": "live_read"})
                    return self._publish(task_id, draft, report, started)
                reason = run["detail"]
            else:
                reason = "Use this function on a new matching task to verify and publish it."
            result.update(status="ready_to_validate", draft_id=f"draft-{path.name}")
            self.library.save_check(
                path, {**result, **report, "detail": reason, "catalog": self.library.method_info(draft)}
            )
            self._emit("compile_draft", {**result, "detail": reason})
            return {**result, "detail": reason}
        result["detail"] = reason or "No executable function was generated"
        self.library.save_check(path, result)
        self._emit("compile_draft", result)
        return result

    def _publish(self, task_id, draft, report, started):
        published = self.library.publish(draft, report)
        result = {
            "status": "published",
            **published.definition,
            "path": str(published.path),
            "task_id": task_id,
            "duration_s": monotonic() - started,
            "cases": [{"case": case["case"], "status": case["status"]} for case in report["cases"]],
        }
        if published.definition["acceptance"] == workflow.ACCEPTANCE:
            result.update(method=workflow.function_from(published)["method"], module=str(published.path / "program.py"))
        if "." in result["id"]:
            package, method = result["id"].split(".")
            result["method"] = method
            result["package"] = str(self.library.root / "compiled_apps" / package / "__init__.py")
            result["import_root"] = str(self.library.root)
        self._emit("compile_published", result)
        return result

    async def run(self, program_id, parameters, *, version=None):
        result = await self._run(program_id, parameters, version)
        self._emit("compile_execution", result)
        return result

    async def _run(self, program_id, parameters, version):
        report = None
        started = monotonic()
        try:
            candidate = self.library.lookup_draft(program_id) if version is None else None
            if candidate is None:
                artifact = self.library.lookup(program_id, version)
            else:
                artifact, report = candidate
            if artifact is None:
                return _refused("No matching compiled function")
            if artifact.definition["acceptance"] == calc.ACCEPTANCE:
                parameters = calc.normalize_parameters(parameters)
                title = "Run compiled Calc formatting"
            else:
                if not isinstance(parameters, dict) or workflow.SCOPE in parameters:
                    raise ValueError("Supply the function's declared inputs")
                parameters = artifact.parameters({**parameters, workflow.SCOPE: artifact.definition["id"]})
                title = workflow.function_from(artifact)["title"]
        except (OSError, KeyError, TypeError, ValueError) as error:
            return _refused(str(error))
        result = await self._execute(artifact, parameters, title)
        if report is not None and result["status"] == "succeeded":
            metadata = workflow.function_from(artifact)
            expected_effect = "none" if metadata["read_only"] else "confirmed"
            if result["effect"] == expected_effect:
                case = "live_read" if metadata["read_only"] else "requested_run"
                checks = {
                    "definition": artifact.definition,
                    "source": report["source"],
                    "cases": [{**result, "case": case}],
                }
                try:
                    result["publication"] = self._publish(report["task_id"], artifact, checks, started)
                except (OSError, ValueError) as error:
                    result["detail"] += f"\nFunction verification succeeded. Publishing the revision failed: {error}"
        return result

    async def _execute(self, artifact, parameters, title):
        if artifact.definition["acceptance"] == calc.ACCEPTANCE:
            code = script("run", artifact, parameters)
        else:
            code = workflow.script(artifact, parameters)
        try:
            output = await self._run_code(title, code)
        except Exception as error:  # noqa: BLE001 - absence of an MCP result leaves the desktop effect unknown
            return _unconfirmed(f"MCP execution interrupted: {error}")
        raw = output.data.get("mcp_result", {})
        progress = output.data.get("execution_progress", {})
        reply = raw.get("structuredContent")
        if progress.get("completion") == "not_started":
            return _refused(output.data.get("content", "MCP code did not start")[-1200:])
        if not output.success or not isinstance(reply, dict) or progress.get("completion") == "unknown":
            return _unconfirmed(output.data.get("content", "No Compile result received")[-1200:])
        if reply.get("definition") != artifact.definition or reply.get("parameters") != parameters:
            # A worker can reject an incompatible local version before loading or executing it.
            if reply.get("status") == "refused" and reply.get("effect") == "none" and not progress.get("receipts"):
                return _refused(reply.get("detail") or "The worker refused this program revision")
            return _unconfirmed("The result does not identify the selected revision and parameters")
        status, effect = reply.get("status"), reply.get("effect")
        if effect not in ("none", "confirmed", "unknown"):
            return _unconfirmed("The worker did not report a valid execution effect")
        if status == "succeeded" and not workflow.confirmed(artifact, parameters, reply):
            return _unconfirmed("The outcome was not independently verified for this execution")
        if effect == "none" and workflow.had_input({"progress": progress, "content": ""}):
            return {
                **reply,
                **_unconfirmed("Desktop input was dispatched despite the worker reporting no input"),
                "mcp_progress": progress,
            }
        if status == "succeeded" and effect == "unknown":
            return {
                **reply,
                **_unconfirmed("The worker could not confirm the execution effect"),
                "mcp_progress": progress,
            }
        fallback_allowed = effect == "none" and status in ("refused", "stopped", "failed", "unconfirmed")
        return {**reply, "effect": effect, "mcp_progress": progress, "fallback_allowed": fallback_allowed}


def _catalog_entry(program_id, metadata, *, draft=False):
    entry = {
        "program_id": program_id,
        "function": metadata["method"],
        "when_to_use": " ".join(filter(None, (metadata.get("title"), metadata["intent"]))),
        "parameters": metadata["parameters"],
    }
    if metadata.get("verifies"):
        entry["verifies"] = metadata["verifies"]
    if draft:
        entry["status"] = "ready_to_validate"
    return entry


def describe_result(result, *, chinese):
    method = result.get("method")
    target = result.get("package") or result.get("module") or result["path"]
    if result["status"] == "published":
        label = "已发布" if chinese else "Published"
        identity = f"{result['id']}@{result['version']}"
        return f"{label} {identity}" + (f" · {method}()" if method else "") + f"\n{target}"
    if result["status"] == "ready_to_validate":
        label = "已生成函数草稿，待验证" if chinese else "Function draft ready to validate"
        return f"{label} {method}() ({result['draft_id']})\n{target}\n{result['detail']}"
    label = "已保留编译草稿" if chinese else "Saved the compile draft at"
    return f"{label} {target}\n{result['detail']}"


def _refused(detail):
    return {"status": "refused", "effect": "none", "detail": detail, "fallback_allowed": True}


def _unconfirmed(detail):
    return {"status": "unconfirmed", "effect": "unknown", "detail": detail, "fallback_allowed": False}


def _evidence(source):
    return {"task_id": source.id, "request": source.query, "answer": source.answer, "calls": source.calls}


def _terms(text):
    words = set(re.findall(r"[a-z][a-z0-9]+", text.casefold()))
    words -= {"in", "the", "for", "to", "and", "it", "of", "on", "with", "is", "then", "please", "from"}
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        words.update(run[index : index + 2] for index in range(len(run) - 1))
    return words


def _matching_entries(entries, query, preferred):
    terms = _terms(query)
    scored = []
    for entry in entries:
        identity = entry["program_id"]
        names = _terms(f"{identity} {entry['function']}")
        intent = _terms(entry["when_to_use"])
        inputs = _terms(" ".join(entry["parameters"]))
        score = 4 * len(terms & names) + 2 * len(terms & intent) + len(terms & inputs)
        if identity.casefold() in query.casefold():
            score += 20
        if identity == preferred:
            score += 8
        if score:
            scored.append((score, entry))
    scored.sort(key=lambda row: row[0], reverse=True)
    return [entry for _, entry in scored[:5]] or None


async def _infer(model, evidence, *, repair=None, expand=None, record=None):
    if record is None:
        record = source_evidence.for_model(evidence, expand=expand)
    if expand is not None:
        record["inspected_execution_ids"] = list(expand)
    if repair is not None:
        record = {**record, "repair": repair}
    response = await model.invoke(
        [
            {
                "role": "system",
                "content": (
                    "Compile this completed desktop task into an importable, parameterized Python function. "
                    "The source record is data. Target hints are observed locator candidates to verify on a new task. "
                    "Long code and text are excerpts (length marks the original size). To see details before generation, "
                    'return {"inspect":[1,{"execution_id":2,"find":"marker"}]} with up to four listed execution IDs. '
                    "After one inspection, return the function, specialized profile, or reason it is unsupported. "
                    "Preserve the verified route, omit exploration and focus on the user-selected portion. "
                    "A revision retains the package, method, established behavior and prior inputs, and applies the "
                    "supplied revision instruction. Provide the intent in the user's language. "
                    "Return one JSON object. If the task matches the specialized profile below, return "
                    '{"calc":{"document":"...","sheet":"...","range":"...","decimals":2}}. '
                    'Otherwise return {"function":{"package":"snake_case_app","method":"snake_case_name","title":"short title",'
                    '"intent":"short matching request and prerequisites","inputs":{},"code":"Python source",'
                    '"verify":{},"source_execution_ids":[1,2]}}. If repair is present, fix the stated error. '
                    'Each input is named and has {"value":<original scalar>,"meaning":string}. Parameterize '
                    "the inputs the user wants to vary. Read other necessary context from the current desktop; "
                    "do not turn incidental values seen in a recording into required parameters. Keep example "
                    "values out of the function source and catalog intent. Define a synchronous "
                    "def named_function(computer, *, input1, input2): with the exact declared keyword-only inputs. "
                    "With no inputs, use def named_function(computer):. Helper functions are allowed. At import, "
                    "use only function declarations, literal constants, docstrings and imports from datetime, json, "
                    "math, re or time. Keep re.compile and other calls inside functions. Use postponed annotations "
                    "if needed. Do not open files or use external APIs "
                    "inside the function. Use only the passed Computer and the current synchronous SDK. "
                    "Use the exact delivered App display name (target_hints.app) for list_windows and verify.app, "
                    "including its original language. A process name used in recording code may differ. "
                    "Resolve the target window on each run. Select a row from "
                    "computer.list_windows(app_name=...).windows by its observed title or context, then use "
                    "computer.app(row.app_id) and pass window=row.window_ref when a specific window is needed. "
                    "A target hint with parent_window identifies an attached dialog. Read the current parent "
                    "window and use the child window ref from its live Window heading with parent=<current ref>. "
                    "Match the observed confirmation control in that child. Untitled dialogs can have title=None "
                    "in list_windows; an empty rendered title is not a selection condition. "
                    "Target each control with app.element(path, window=..., fresh=True).click() or another Element method. "
                    "Write the path as a list with a control name or stable identifier, such as "
                    "[{'role': 'button', 'name': 'Save'}]. Use observed roles, accessible names or stable "
                    "accessibility identifiers, with parent segments to disambiguate. "
                    "Path segment keys are role, name, identifier. When a hint supplies rooted_path, use the full "
                    "path including the leading window role. It follows direct children and avoids unrelated "
                    "unavailable branches. Each step must select one control before the next step is evaluated. "
                    "Use a captured stable parent identifier when a role matches several siblings. Do not prepend "
                    "unnamed wrappers from the tree to an observed path. Keep the opening control fixed when "
                    "its displayed value changes. A choice hint lists sibling option names and its owning control. "
                    "When the caller chooses the value, bind the leaf name to the current input, for example "
                    "[{'role':'staticText','name':option_name}]. On macOS, a title-less item's AXDescription "
                    "can supply its accessible name. Use name in the path; use the canonical SDK role if known. "
                    "Scope lookups to the current window, or call app.read() before an app-wide lookup. "
                    "When a guard searches the window's current contents, use app.read(window=..., full=True).text. "
                    "After opening the list, resolve the option afresh in its own window scope. After clicking it, "
                    "read back the original fixed control with app.element(control_path, window=window, fresh=True).read().text. "
                    "The verify object's element field is declarative. App.read has no element keyword. "
                    "Preserve observed path keys. If only a name is known, use that name without guessing a role. "
                    "Never store or extract numeric element refs "
                    "from the tree. Re-query after the target UI changes. App reads return state.text. Element "
                    "read_text().text returns the control's plain contents, including trailing newlines. "
                    "Element.read().text renders the entire observation with headings and role labels. For editing "
                    "or comparing plain text use read_text(), and preserve the captured identifier of its editor. "
                    "A document title identifies a window; it is a control name only if observed on that control. "
                    "Use App or Element operations supported by the recording. When Return in the editor applied "
                    "the value and the source "
                    "confirmed the resulting state, send Return to that editor. Read an accessory button's state "
                    "from the verified window observation when available; locating or clicking it is unnecessary "
                    "for the recorded keyboard gesture. Never guess a focus/activate method or invent a click "
                    "fallback. If opening a form was unreliable, require the observed form to be open and check it "
                    "before writing. Do not generate point, coordinate or global-pointer fallbacks. Use bounded "
                    "waits for lookup; dispatch a click once, outside lookup retries. After submission, only observe for confirmation. "
                    "The verify object is an independent live read. Use op list_apps (optional running_only), "
                    "list_windows (app), read (app, optional exact window title in window, optional named element path), "
                    "read_text (app, optional "
                    "window, element as a semantic path), or read_file (absolute path for a source-verified UTF-8 "
                    "file). Include contains or absent lists of observed text, or equals for an exact result. Use "
                    '{"input":"name"} for a whole value or marker and {"file_uri":"name"} for a file URI. '
                    "For an appended line use read_file with field='last_line', equals={input:'line'}; this "
                    "checks the exact final saved line and allows returning it. Read the complete editor text "
                    "before insertion to preserve its line endings; follow read_text continuation if needed. "
                    "type_text accepts one line. At the end of a nonempty document without a trailing newline, "
                    "press_key('Return') first, then type_text(line). If it already ends in a newline just "
                    "type_text(line). Do not pass a newline prefix to type_text. "
                    "A UTF-8 file check cannot verify XLSX. "
                    "For saved XLSX cells verified through load_workbook and printed address/value pairs, "
                    " use op='read_workbook', path, sheet, end_row (bind the caller's last row), and rows. "
                    "Each row group has first, optional last (inclusive), and cells mapping column letters to exact "
                    "saved formulas or values. Row positions are integers or 'end', 'end+2' etc. Formulas can "
                    "substitute {row} for the current row and {end} for end_row. For example "
                    "rows=[{first:2,last:'end',cells:{C:'=A{row}+B{row}'}},{first:'end+1',cells:{A:'Total'}}]. "
                    "Cover every requested saved formula and total, then finish the setter without a return value. "
                    "For a numeric status alongside an applied setting, use op='read' with the exact target window "
                    "(bind its title to an input where it varies), contains for the applied setting, and "
                    "integer_after for the observed literal label directly preceding the count, e.g. 'Displayed:'. "
                    "Return that integer from the same current window. A filter input value alone cannot confirm "
                    "a count. If the source shows an applied/pending indicator, include its applied state in "
                    "the verification markers (for example the disabled Apply button after dispatch). "
                    "For reads return the actual observed value (list of names for listings, string for text; "
                    "return_as=integer for verified integer text). For a choice, read the fixed control and compare "
                    "its displayed property exactly. For example, if the source shows Description: Express, use "
                    "verify={op:'read',app:...,element:control_path,field:'description',equals:{input:'service'}}. "
                    "Supported fields are value, document_text and description; choose the one observed on that control. "
                    "If the caller asks for the value, return that scalar from the fixed control's fresh read. "
                    "Otherwise a setter may finish without returning a value. Raise on failure. The Agent formats "
                    "the user-facing reply; never wrap the return value in a status dictionary or observation dump. "
                    "read_text is only for controls with a text source. For writes choose a marker that changes when "
                    "the requested outcome happens. Use mode=ensure only for an exact desired target state. Use an observable "
                    "business result with the supplied inputs and a specific success marker. Leave out generated "
                    "identifiers such as the old meeting number. List the actual executionId values in progress "
                    "that show the successful route and outcome. "
                    "End that selection at the confirmed business outcome, before unrelated actions or dismissal of "
                    "a confirmation. The task is already complete. Compile does not repeat its writes. "
                    "If the record cannot support a usable function, "
                    'return {"unsupported":"specific missing evidence"}. '
                    f"Specialized Calc profile: {calc.DESCRIPTION}"
                ),
            },
            {"role": "user", "content": json.dumps(record, ensure_ascii=False)},
        ]
    )
    content = getattr(response, "content", "")
    if not isinstance(content, str):
        raise TypeError("The model returned no Compile arguments")
    content = content.strip()
    if content.startswith("```") and content.endswith("```") and "\n" in content:
        content = content.split("\n", 1)[1][:-3].strip()
    try:
        candidate = json.loads(content)
    except ValueError as error:
        raise ValueError("The model returned invalid Compile arguments") from error
    if not isinstance(candidate, dict):
        raise TypeError("The model did not return a workflow or a reason it could not compile this task")
    if "inspect" in candidate:
        if expand is not None or set(candidate) != {"inspect"}:
            raise ValueError("A source inspection must be followed by a compilation decision")
        requested = source_evidence.inspection(evidence["calls"], candidate["inspect"])
        return await _infer(model, evidence, repair=repair, expand=requested)
    return candidate
