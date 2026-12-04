# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Draft and publish exact program snapshots in the Agent's local library."""

import hashlib
import json
import keyword
import logging
import os
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from . import calc, workflow
from .artifact import Artifact, canonical, fingerprint

_VERSION = re.compile(r"[0-9a-f]{32}")
_WORKFLOW_ID = re.compile(r"workflow-[0-9a-f]{16}")
_METHOD_ID = re.compile(r"([a-z][a-z0-9_]{0,63})\.([a-z][a-z0-9_]{0,79})")
logger = logging.getLogger(__name__)


def _current_constraints(program_id):
    if program_id in (calc.ID, calc.LEGACY_ID):
        return calc.revision()
    package, _, method = program_id.partition(".")
    return workflow.revision({"package": package, "method": method})


@contextmanager
def _publication_lock(directory):
    """Serialize pointer replacement for this method across independent Agent processes."""
    with (directory / ".publish.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield  # Closing the file releases either native lock, including when publication fails.


def _package_method(program_id):
    match = _METHOD_ID.fullmatch(program_id)
    if match and not any(keyword.iskeyword(part) for part in match.groups()):
        return match.groups()
    return None


def _install_package(directory, package, staging):
    """Expose the app module atomically so an import cannot cache an empty namespace."""
    destination = directory / package
    if (destination / "__init__.py").is_file():
        return
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    module = staging / "package"
    module.mkdir(mode=0o700)
    class_name = "".join(part.capitalize() for part in package.split("_"))
    if keyword.iskeyword(class_name):
        class_name += "App"
    (module / "__init__.py").write_text(
        f'"""Published methods for the {package} application."""\n\n'
        "from computer_use_agent.compile.packages import PublishedApp\n\n\n"
        f"class {class_name}(PublishedApp, module_file=__file__):\n"
        f'    """Verified {package} operations bound to your Computer session."""\n',
        encoding="utf-8",
    )
    try:
        module.rename(destination)
    except OSError:
        if not (destination / "__init__.py").is_file():
            raise


def _check_evidence(artifact, report):
    if report.get("definition") != artifact.definition:
        raise ValueError("Validation did not cover this program revision")
    source = report.get("source", {})
    if source.get("status") != "succeeded":
        raise ValueError("The source task's saved outcome could not be confirmed")
    provenance = json.loads((artifact.path / "source.json").read_text(encoding="utf-8"))
    if artifact.definition["acceptance"] == workflow.ACCEPTANCE:
        metadata = _check_function_source(artifact, source, provenance)
        cases = report.get("cases", [])
        expected = "live_read" if metadata["read_only"] else "requested_run"
        if len(cases) != 1 or cases[0].get("case") != expected:
            raise ValueError("The generated function still needs a verified execution")
        case = cases[0]
        parameters = artifact.parameters(case.get("parameters"))
        if not workflow.confirmed(artifact, parameters, case):
            raise ValueError("Execution did not verify this function revision and input")
        if case.get("effect") != ("none" if metadata["read_only"] else "confirmed"):
            raise ValueError("The verified execution did not exercise the function's intended effect")
        return provenance
    if artifact.definition["acceptance"] != calc.ACCEPTANCE:
        raise ValueError("This revision uses an older format. Compile the task again to generate a function.")
    if source.get("parameters") != provenance["parameters"]:
        raise ValueError("Validation did not cover the source task parameters")
    expected = ("positive", "different_parameters", "missing_sheet")
    cases = report.get("cases", [])
    if tuple(case.get("case") for case in cases) != expected:
        raise ValueError("Validation requires two positive cases and the missing-sheet case")
    first, second, negative = cases
    for case in (first, second):
        if case.get("status") != "succeeded" or case.get("acceptance", {}).get("value") != "TRUE":
            raise ValueError(f"Validation failed for {case['case']}: {case.get('detail', 'unconfirmed')}")
    for key in ("document", "sheet", "range", "decimals"):
        if first["parameters"][key] == second["parameters"][key]:
            raise ValueError(f"Positive fixtures must vary {key}")
    if negative.get("status") != "refused" or negative.get("effect") != "none" or negative.get("unchanged") is not True:
        raise ValueError(f"Missing-sheet case did not refuse before input: {negative.get('detail', '')}")
    for case in cases:
        parameters = artifact.parameters(case["parameters"])
        scope, expected_hash = artifact.expectation(parameters)
        acceptance = case.get("acceptance")
        if not acceptance:
            if case is negative:
                continue
            raise ValueError("Missing case acceptance")
        evidence = acceptance["evidence"]
        checked_scope = (acceptance["condition"], acceptance["scope"])
        checked_execution = (evidence["execution_id"], evidence["expected_sha256"])
        if checked_scope != (artifact.definition["acceptance"], scope) or checked_execution != (
            case["execution_id"],
            expected_hash,
        ):
            raise ValueError("Validation receipt did not match its fixture and execution")
    return provenance


def _check_function_source(artifact, source, provenance):
    if source.get("evidence_sha256") != fingerprint(provenance):
        raise ValueError("Validation did not cover the recorded task")
    return workflow.function_from(artifact)


class Library:
    def __init__(self, root: Path):
        self.root = root.expanduser()

    def _revisions(self, program_id):
        parts = _package_method(program_id)
        if parts:
            package, method = parts
            return self.root / "compiled_apps" / package / "_methods" / method
        return self.root / "published" / program_id

    @staticmethod
    def method_info(artifact):
        if artifact.definition["acceptance"] == calc.ACCEPTANCE:
            return {
                "package": "calc",
                "method": "format_number_range",
                "title": "Format a numeric cell range",
                "intent": calc.DESCRIPTION,
                "parameters": calc.PARAMETERS,
            }
        metadata = workflow.function_from(artifact)
        fields = ("package", "method", "title", "intent", "parameters")
        entry = {key: metadata[key] for key in fields if key in metadata}
        verify = metadata["verify"]
        entry["verifies"] = {key: verify[key] for key in ("op", "field", "integer_after") if key in verify}
        return entry

    def draft(self, source_task_id: str, parameters: dict) -> Artifact:
        version = uuid4().hex
        source = calc.PROGRAM.encode()
        manifest = {
            "api": "computer-use.program.v1",
            "id": calc.ID,
            "version": version,
            "entry": "program.py",
            "source_sha256": hashlib.sha256(source).hexdigest(),
            "parameters": calc.PARAMETERS,
            "acceptance": {
                "condition": calc.ACCEPTANCE,
                "scope_parameter": "document",
                "expected_parameters": list(calc.PARAMETERS),
            },
            "constraints": calc.revision(),
        }
        path = self.root / "drafts" / version
        path.mkdir(parents=True, mode=0o700)
        (path / "manifest.json").write_text(canonical(manifest) + "\n", encoding="utf-8")
        (path / "program.py").write_bytes(source)
        (path / "README.md").write_text(
            "# Calc.format_number_range()\n\n"
            f"{calc.DESCRIPTION}\n\n"
            "Add the Compile library root to PYTHONPATH, then use the published method:\n\n"
            "```python\nfrom compiled_apps.calc import Calc\n\n"
            "Calc(computer).format_number_range(document=document, sheet=sheet, range=cell_range, decimals=2)\n```\n",
            encoding="utf-8",
        )
        (path / "source.json").write_text(
            canonical({"task_id": source_task_id, "parameters": parameters}) + "\n", encoding="utf-8"
        )
        return Artifact.read(path)

    def record_source(self, evidence):
        path = self.root / "drafts" / uuid4().hex
        path.mkdir(parents=True, mode=0o700)
        (path / "source.json").write_text(canonical(evidence) + "\n", encoding="utf-8")
        return path

    @staticmethod
    def function_draft(path, proposal, *, read_only, choice_paths=()):
        metadata, examples = workflow.prepare(proposal, read_only=read_only, choice_paths=choice_paths)
        source = workflow.program(proposal["code"], metadata)
        digest = hashlib.sha256(source).hexdigest()
        program_id = f"workflow-{digest[:16]}"
        if "package" in metadata:
            program_id = f"{metadata['package']}.{metadata['method']}"
            if _package_method(program_id) is None:
                raise ValueError("Use snake_case Python identifiers for the package and its method")
            if program_id == calc.ID:
                raise ValueError(f"{program_id} uses the saved workbook validation profile")
        parameters = {name: {"type": spec["type"]} for name, spec in metadata["parameters"].items()}
        schema = {workflow.SCOPE: {"type": "string", "enum": [program_id]}, **parameters}
        manifest = {
            "api": "computer-use.program.v1",
            "id": program_id,
            "version": path.name,
            "entry": "program.py",
            "source_sha256": digest,
            "parameters": schema,
            "acceptance": {
                "condition": workflow.ACCEPTANCE,
                "scope_parameter": workflow.SCOPE,
                "expected_parameters": list(schema),
            },
            "constraints": workflow.revision(metadata),
        }
        (path / "manifest.json").write_text(canonical(manifest) + "\n", encoding="utf-8")
        (path / "program.py").write_bytes(source)
        (path / "README.md").write_text(workflow.readme(metadata), encoding="utf-8")
        return Artifact.read(path), metadata, examples

    @staticmethod
    def save_check(path, report):
        with TemporaryDirectory(dir=path, prefix=".check-") as directory:
            pending = Path(directory) / "check.json"
            pending.write_text(canonical(report) + "\n", encoding="utf-8")
            pending.replace(path / "check.json")

    def lookup_draft(self, draft_id):
        if not isinstance(draft_id, str) or not draft_id.startswith("draft-"):
            return None
        version = draft_id.removeprefix("draft-")
        if _VERSION.fullmatch(version) is None:
            return None
        path = self.root / "drafts" / version
        try:
            report = json.loads((path / "check.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        if report.get("status") != "ready_to_validate":
            return None
        artifact = Artifact.read(path)
        source = report.get("source", {})
        if report.get("definition") != artifact.definition or source.get("status") != "succeeded":
            raise ValueError("Draft validation does not cover the selected revision")
        _check_function_source(artifact, source, json.loads((path / "source.json").read_text(encoding="utf-8")))
        return artifact, report

    def candidates(self):
        checks = (self.root / "drafts").glob("*/check.json")
        return [
            f"draft-{path.parent.name}" for path in sorted(checks, key=lambda file: file.stat().st_mtime, reverse=True)
        ]

    def draft_records(self):
        """Read the ready-draft index. Older drafts acquire metadata from their checked artifact."""
        for draft_id in self.candidates():
            version = draft_id.removeprefix("draft-")
            if not _VERSION.fullmatch(version):
                continue
            path = self.root / "drafts" / version
            try:
                report = json.loads((path / "check.json").read_text(encoding="utf-8"))
                if not isinstance(report, dict) or report.get("status") != "ready_to_validate":
                    continue
                definition = report["definition"]
                if definition["version"] != version or not isinstance(definition["id"], str):
                    continue
                if definition["constraints"] != _current_constraints(definition["id"]):
                    continue
                if not isinstance(report.get("catalog"), dict):
                    try:
                        artifact = Artifact.read(path)
                    except ValueError as error:
                        # An edited legacy draft is ineligible for discovery. Explicit lookup reports the error.
                        logger.debug("Skipping invalid Compile draft %s: %s", path, error)
                        continue
                    if artifact.definition != report["definition"]:
                        continue
                    report["catalog"] = self.method_info(artifact)
                yield draft_id, report
            except (OSError, ValueError, KeyError, TypeError):
                logger.warning("Cannot read compiled method draft %s", path, exc_info=True)

    def publish(self, draft: Artifact, report: dict):
        try:
            _check_evidence(draft, report)
        except (ValueError, KeyError, TypeError):
            if draft.definition["acceptance"] == calc.ACCEPTANCE:
                self.save_check(draft.path, report)
            raise
        # Once the requested execution verified the result, only filesystem publication
        # remains. A restarted host must never re-offer the write as an executable draft.
        self.save_check(draft.path, {**report, "status": "verified"})
        program_id = draft.definition["id"]
        parent = self._revisions(program_id)
        version = draft.definition["version"]
        destination = parent / version
        with TemporaryDirectory(dir=self.root, prefix=".publish-") as staging:
            temporary = Path(staging)
            snapshot = temporary / "revision"
            snapshot.mkdir(mode=0o700)
            (snapshot / "manifest.json").write_text(draft.manifest_json + "\n", encoding="utf-8")
            (snapshot / "program.py").write_bytes(draft.source)
            (snapshot / "check.json").write_text(canonical(report) + "\n", encoding="utf-8")
            (snapshot / "source.json").write_bytes((draft.path / "source.json").read_bytes())
            for name in ("README.md", "proposal.json"):
                if (draft.path / name).is_file():
                    (snapshot / name).write_bytes((draft.path / name).read_bytes())
            # Check the snapshot's *copied* provenance before installing it. A concurrent
            # draft repair must never switch the pointer to a revision that fails lookup.
            provenance = _check_evidence(Artifact.read(snapshot), report)
            parts = _package_method(program_id)
            if parts:
                _install_package(self.root / "compiled_apps", parts[0], temporary)
            parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            pointer = temporary / "current"
            index = {
                "version": version,
                "definition": fingerprint(draft.definition),
                "constraints": draft.manifest["constraints"],
                "catalog": self.method_info(draft),
            }
            pointer.write_text(canonical(index) + "\n", encoding="utf-8")
            with _publication_lock(parent):
                self._activate(draft, report, provenance.get("revision"), snapshot, destination, pointer)
        self.save_check(draft.path, {**report, "status": "published"})
        return Artifact.read(destination)

    def recover_publications(self):
        """Finish interrupted filesystem publication from its receipt, without desktop execution."""
        for check in (self.root / "drafts").glob("*/check.json"):
            try:
                report = json.loads(check.read_text(encoding="utf-8"))
                if isinstance(report, dict) and report.pop("status", None) == "verified":
                    self.publish(Artifact.read(check.parent), report)
            except (ValueError, TypeError, KeyError, OSError):
                logger.warning("Could not finish publishing verified draft %s", check.parent, exc_info=True)

    def _activate(self, draft, report, base, snapshot, destination, pointer):
        program_id = draft.definition["id"]
        current_path = destination.parent / "current.json"
        try:
            current = json.loads(current_path.read_text(encoding="utf-8"))["version"]
        except FileNotFoundError:
            current = None
        if destination.is_dir():
            existing = self.lookup(program_id, destination.name)
            if existing.definition != draft.definition:
                raise ValueError("An existing revision has a different implementation")
            previous = destination / "previous.json"
            if current == destination.name or not previous.exists():
                return
            # Resume after interruption between rename and replace, while preserving a
            # newer selection if a duplicate publication arrives after another revision.
            if json.loads(previous.read_text(encoding="utf-8")) != current:
                return
        if base and (base["id"] != program_id or base.get("published_version", base["version"]) != current):
            detail = f"Publication conflict: {program_id} has changed since this revision was created"
            self.save_check(draft.path, {**report, "status": "superseded", "detail": detail})
            raise ValueError(detail)
        if not destination.exists():
            (snapshot / "previous.json").write_text(canonical(current) + "\n", encoding="utf-8")
            snapshot.rename(destination)
        os.replace(pointer, current_path)

    def lookup(self, program_id: str = calc.ID, version: str | None = None) -> Artifact | None:
        if not isinstance(program_id, str):
            return None
        if (
            program_id != calc.LEGACY_ID
            and _WORKFLOW_ID.fullmatch(program_id) is None
            and not _package_method(program_id)
        ):
            return None
        parent = self._revisions(program_id)
        current = None
        if version is None:
            try:
                current = json.loads((parent / "current.json").read_text(encoding="utf-8"))
            except FileNotFoundError:
                return None
            version = current["version"]
        if not isinstance(version, str) or _VERSION.fullmatch(version) is None:
            raise ValueError("Invalid program version")
        path = parent / version
        artifact = Artifact.read(path)
        if artifact.definition["id"] != program_id or artifact.definition["version"] != version:
            raise ValueError("Published program identity does not match its path")
        if current and current["definition"] != fingerprint(artifact.definition):
            raise ValueError("Published program runtime has changed; compile again")
        if artifact.definition["acceptance"] == calc.ACCEPTANCE and artifact.manifest["constraints"] != calc.revision():
            raise ValueError("Published program implementation has changed; compile again")
        _check_evidence(artifact, json.loads((path / "check.json").read_text(encoding="utf-8")))
        return artifact

    def _pointers(self):
        for pointer in (self.root / "published").glob("*/current.json"):
            yield pointer.parent.name, pointer
        for pointer in (self.root / "compiled_apps").glob("*/_methods/*/current.json"):
            yield f"{pointer.parents[2].name}.{pointer.parent.name}", pointer

    def entries(self):
        return [name for name, _ in sorted(self._pointers(), key=lambda item: item[1].stat().st_mtime_ns, reverse=True)]

    def catalog_records(self):
        """Yield inexpensive index hints. Execution always revalidates the selected artifact."""
        for program_id, pointer in self._pointers():
            try:
                entry = json.loads(pointer.read_text(encoding="utf-8"))
                if not isinstance(entry, dict) or not isinstance(entry.get("version"), str):
                    continue
                if not _VERSION.fullmatch(entry["version"]):
                    continue
                constraints = entry.get("constraints")
                if constraints is None:
                    manifest = pointer.parent / entry["version"] / "manifest.json"
                    constraints = json.loads(manifest.read_text(encoding="utf-8"))["constraints"]
                if constraints == _current_constraints(program_id):
                    yield program_id, entry
            except (OSError, ValueError, TypeError, KeyError):
                logger.warning("Cannot read compiled method index %s", pointer, exc_info=True)
