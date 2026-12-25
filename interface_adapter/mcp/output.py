# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Model-facing content: block limits, observation buffering, and delivery baselines.

The server and worker each own their OutputBuffer. Only the worker owns an
ObservationPresenter and per-execution ObservationOutput; co-location does not
share their state across processes. Delivered baselines persist for this session.
"""

from dataclasses import dataclass, replace
from secrets import token_hex

from computer_use.client.images import image_output_scope
from computer_use.identity import WeakIdentityMap
from computer_use.interaction.read.delivery.baseline.model import BaselineInput
from computer_use.interaction.read.delivery.baseline.passes.assemble_baseline import stage as assemble_baseline
from computer_use.interaction.read.delivery.baseline.passes.publish_observation import stage as publish_observation
from computer_use.interaction.read.delivery.baseline.pipeline import BaselinePublicationPipeline
from computer_use.interaction.read.delivery.coverage import has_unconfirmed_missing
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument, scoped_note_offsets
from computer_use.interaction.read.delivery.diff.model import DeliverySelection
from computer_use.interaction.read.delivery.diff.pipeline import DeliverySelectionPipeline
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.interaction.read.presentation.headers import ImageHeader, InterfaceHeader
from computer_use.interaction.read.presentation.rendering.document import prepare_document
from computer_use.interaction.read.presentation.rendering.document.formatting import format_document
from computer_use.json import dumps, utf8
from computer_use.pipeline.core import Control
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation import ObservationDocument
from computer_use.session.observation_data import observation_data

from .baseline_store import DeliveredBaselineStore

_DELIVERED_LINE_LIMIT = 240


def compact_delivered_tree(text):
    """Shorten oversized delivered lines. Captured facts and later diffs stay complete."""
    if not isinstance(text, str) or not text:
        return text
    lines = []
    for line in text.splitlines():
        if len(line) > _DELIVERED_LINE_LIMIT:
            line = line[: _DELIVERED_LINE_LIMIT - 2] + " …"
        lines.append(line)
    compacted = "\n".join(lines)
    if text.endswith("\n"):
        compacted += "\n"
    return compacted


def observation_stdout(entries, index):
    """Return stdout printed while this observation was the latest capture.

    A plain print does not flush the queued observation, so the printed block
    can sit in front of that observation in the output list. The capture serial
    is what binds the printed line to the observation it came from.
    """
    observation = entries[index].get("observation") or {}
    serial = observation.get("deliverySerial")
    if not serial:
        return ""
    chunks = []
    for entry in entries:
        if entry.get("kind") == "block" and entry.get("stdout") and entry.get("observationSerial") == serial:
            chunks.append(entry["block"].get("text") or "")
    return "\n".join(chunks)


def script_selected_view(stdout, text, captured=""):
    """Return a short delivery when the script already printed lines from this observation."""
    if not isinstance(stdout, str) or not isinstance(text, str):
        return None
    if not stdout or not text:
        return None
    if len(stdout) >= len(text):
        return None
    known = {line.strip() for line in text.splitlines() if line.strip()}
    if isinstance(captured, str):
        known.update(line.strip() for line in captured.splitlines() if line.strip())
    chosen = []
    for line in stdout.splitlines():
        chosen_line = line.strip()
        if len(chosen_line) >= 8 and chosen_line in known and chosen_line not in chosen:
            chosen.append(chosen_line)
    delivered_lines = [line for line in text.splitlines() if line.strip()]
    if not chosen or len(chosen) >= len(delivered_lines):
        return None
    heading = text.splitlines()[0]
    body = "\n".join(chosen)
    return heading + "\n" + body + "\nDelivered view: the script printed the requested lines."


def _single_header(document: ObservationDocument | None, kind: str):
    if not isinstance(document, DisplayDocument):
        return None
    headings = [part.values[0] for part in document.parts if isinstance(part, DisplayText) and part.kind == kind]
    return headings[0] if len(headings) == 1 else None


def observed_window(document: ObservationDocument | None, *, catalogue=False):
    """Return one captured SDK window for the local host, independent of rendered text."""
    header = _single_header(document, "interface_header")
    if not isinstance(header, InterfaceHeader):
        return None
    if header.application_ref is None or not header.application.strip():
        return None
    # A reported keyboard focus or a detailed AX tree cannot select one of
    # several app windows. A scoped request can include attached descendants.
    # A native-only window has no AX role, but its exact physical member can
    # still be selected by an SDK read and verified against the live catalogue.
    physical = set()
    if catalogue:
        physical = {
            item["window"]
            for item in header.directory.get("surfaces", ())
            if item["kind"] == "window" and item["nativeWindow"]
        }
    candidates = []
    for item in header.scoped:
        if item.content_host is not None:
            continue
        native_only = item.content_kind == "unknown" and item.native_window in physical
        if item.content_kind == "window" or native_only:
            candidates.append(item)
    if header.scope == "window":
        candidates = [item for item in candidates if item.ref == header.scope_root]
    if len(candidates) != 1:
        return None
    window = candidates[0]
    if window.scope_confirmed is False:
        return None
    if not window.title.strip():
        # During navigation AX can briefly omit the title. A catalogue lookup
        # still has an exact SDK identity, independent of screenshot delivery.
        if not catalogue and (header.scope != "window" or not scoped_window_image(document, window.ref)):
            return None
    elif not catalogue and any(item.ref != window.ref and item.title == window.title for item in header.windows):
        return None
    return {
        "app": header.application,
        "title": window.title,
        "appId": header.application_ref,
        "windowRef": window.ref,
    }


def scoped_window_image(document: ObservationDocument, window_ref: int) -> bool:
    """A window observation may include the root's confirmed attached content."""
    image = _single_header(document, "image_header")
    interface = _single_header(document, "interface_header")
    if not isinstance(image, ImageHeader) or not isinstance(interface, InterfaceHeader):
        return False
    if image.kind not in ("single", "composite") or window_ref not in image.windows:
        return False
    if image.kind == "composite" and (interface.scope != "window" or interface.scope_root != window_ref):
        return False
    # SDK scope membership is already restricted to the root and proved descendants.
    # Public references can alias a popup to its host, so also check each native member.
    members = {item.native_window: item.ref for item in interface.scoped}
    displayed = [item for item in image.captures if item["displayed"]]
    if not all(item["scopeConfirmed"] is True and item["window"] in members for item in displayed):
        return False
    return any(members[item["window"]] == window_ref and item["ref"] == window_ref for item in displayed)


@dataclass
class OutputReservation:
    bytes: int = 0
    text: int = 0
    blocks: int = 0


class OutputBuffer:
    BYTE_LIMIT = 8 * 1024 * 1024
    BLOCK_LIMIT = 128
    TEXT_LIMIT = 256 * 1024
    LIMIT_ERROR = "Output limit reached (8 MiB / 128 blocks); this block was omitted."
    READ_OMITTED = "Further read results omitted (MCP output limit)."

    def __init__(self):
        self.content = []
        self._bytes = self._text_bytes = 0
        self._merge_text = False
        self._stdout = []
        self._slots = None
        self._read_positions = []
        self._readback = []
        self._readback_prefix = 0
        self._readback_slots = {}
        self._read_bytes = self._read_count = 0
        self._read_omitted = False

    @property
    def remaining_bytes(self):
        return self.BYTE_LIMIT - self._bytes

    @property
    def remaining_text_bytes(self):
        return self.TEXT_LIMIT - self._text_bytes

    @staticmethod
    def encoded_size(block):
        if isinstance(block, dict) and block.get("type") == "image":
            # PNG base64 needs no JSON escaping. Measure the actual envelope
            # without copying megabytes for each admission or caption change.
            data = block.get("data")
            plain_ascii = isinstance(data, str) and data.isascii() and data.isprintable()
            if plain_ascii and '"' not in data and "\\" not in data:
                return len(data) + len(utf8(dumps({**block, "data": ""})))
        return len(utf8(dumps(block)))

    @classmethod
    def cost(cls, block, *, merged=False):
        return OutputReservation(
            bytes=cls.encoded_size(block["text"] if merged else block),
            text=len(utf8(block["text"])) + int(merged) if block["type"] == "text" else 0,
            blocks=int(not merged),
        )

    @staticmethod
    def merges(previous, block, *, previous_merge, merge):
        return previous is not None and previous_merge and merge and previous["type"] == block["type"] == "text"

    def admits(self, *blocks, reserved=None):
        """Check consecutive unmerged blocks without depositing partial output."""
        if reserved is None:
            reserved = OutputReservation()
        return (
            len(self.content) + len(blocks) + reserved.blocks <= self.BLOCK_LIMIT
            and sum(len(utf8(block["text"])) for block in blocks if block["type"] == "text") + reserved.text
            <= self.remaining_text_bytes
            and sum(map(self.encoded_size, blocks)) + reserved.bytes <= self.remaining_bytes
        )

    def replace(self, *pairs, reserved=None):
        """Replace already admitted blocks only if their combined size still fits."""
        if reserved is None:
            reserved = OutputReservation()
        byte_delta = sum(self.encoded_size(new) - self.encoded_size(old) for old, new in pairs)
        text_delta = sum(
            len(utf8(new.get("text", ""))) - len(utf8(old.get("text", ""))) for old, new in pairs
        )
        if (
            self._bytes + byte_delta + reserved.bytes > self.BYTE_LIMIT
            or text_delta + reserved.text > self.remaining_text_bytes
        ):
            return False
        for old, new in pairs:
            old.clear()
            old.update(new)
        self._bytes += byte_delta
        self._text_bytes += text_delta
        return True

    def append_terminal_diagnostic(self, message, *, reserved=None):
        if message is None:
            return self.admits(reserved=reserved)
        block = {"type": "text", "text": message}
        if self.admits(block, reserved=reserved):
            self.append(block)
            return True
        if not self.content or self.content[-1]["type"] != "text":
            return False
        # A full block list can still have space in its trailing text.
        tail = self.content[-1]
        return self.replace((tail, {**tail, "text": f"{tail['text']}\n\n{message}"}), reserved=reserved)

    def reclaim_stdout_for_diagnostic(self, message, reserved=None) -> bool:
        """Make room on failure by shortening printed text, without changing receipts or images."""
        tail = next((block for block in reversed(self.content) if block["type"] == "text"), None)
        if not self._stdout or tail is None or message is None:
            return False
        reserved = reserved or OutputReservation()
        suffix = f"\n\n[Printed text shortened to show the error.]\n{message}"
        text_short = len(utf8(suffix)) + reserved.text - self.remaining_text_bytes
        bytes_short = self._bytes + self.encoded_size(suffix) - 2 + reserved.bytes - self.BYTE_LIMIT
        cuts = {}
        for block, start, end in reversed(self._stdout):
            needed = max(text_short, bytes_short)
            if needed <= 0:
                break
            first = max(start, end - needed)
            removed = block["text"][first:end]
            cuts.setdefault(id(block), (block, []))[1].append((first, end))
            text_short -= len(utf8(removed))
            bytes_short -= self.encoded_size(removed) - 2
        if text_short > 0 or bytes_short > 0:
            return False
        cuts.setdefault(id(tail), (tail, []))
        pairs = []
        for block, spans in cuts.values():
            text = block["text"]
            portions, end = [], len(text)
            for left, right in spans:
                portions.append(text[right:end])
                end = left
            shortened = text[:end] + "".join(reversed(portions))
            pairs.append((block, dict(block, text=shortened + (suffix if block is tail else ""))))
        return self.replace(*pairs, reserved=reserved)

    def append(self, block, merge_text=False, *, stdout=False):
        reason = self.append_if_fits(block, merge_text, stdout=stdout)
        if reason is not None:
            raise RuntimeError(reason)

    def append_if_fits(self, block, merge_text=False, *, stdout=False) -> str | None:
        """Append atomically or return the budget violation without changing the buffer."""
        last = self.content[-1] if self.content else None
        merged = self.merges(last, block, previous_merge=self._merge_text, merge=merge_text)
        cost = self.cost(block, merged=merged)
        if self._bytes + cost.bytes > self.BYTE_LIMIT or len(self.content) + cost.blocks > self.BLOCK_LIMIT:
            return self.LIMIT_ERROR
        if cost.text > self.remaining_text_bytes:
            return "Output limit reached (256 KiB UTF-8 text per call); this text block was omitted."
        self._bytes += cost.bytes
        self._text_bytes += cost.text
        start = 0
        if merged:
            start = len(last["text"]) + 1
            last["text"] += "\n" + block["text"]
        else:
            self.content.append(block)
        if stdout and block["text"]:
            destination = last if merged else block
            end = len(destination["text"])
            if self._stdout and self._stdout[-1][0] is destination and self._stdout[-1][2] + 1 == start:
                start = self._stdout.pop()[1]
            self._stdout.append((destination, start, end))
        self._merge_text = merge_text
        if self._slots is not None:
            self._slots.append((dict(block) if merge_text else block, merge_text))

        return None

    def append_read(self, text):
        """Retain a bounded prefix of automatic reads separately from required output."""
        if self._read_omitted:
            return None
        if self._slots is None:
            self._readback_prefix = len(self._readback)
            self._slots = [(block, False) for block in self.content]
            if self._merge_text:
                self._slots[-1] = (dict(self.content[-1]), True)
        size = len(utf8(text)) + int(bool(self._read_positions))
        if self._read_bytes + size > self.TEXT_LIMIT:
            self._read_omitted = True
            text = self.READ_OMITTED
        self._read_positions.append(len(self._slots))
        self._slots.append(text)
        self._read_count += 1
        self._read_bytes += size
        return len(self._read_positions) - 1, text

    def pin_read(self, index):
        """Charge an explicitly printed read as stdout, keeping its original position."""
        position = self._read_positions[index]
        block = {"type": "text", "text": self._slots[position]}
        self.append(block, True, stdout=True)
        self._slots[position] = self._slots.pop()
        self._read_count -= 1

    def mark_readback(self, text):
        """Record the latest SDK text, never nearby stdout or omission notices."""
        if not text:
            return
        if self._slots is not None:
            # Optional reads are reflowed at final delivery. Record their slot until then.
            self._readback_slots[len(self._slots) - 1] = len(text)
            if not isinstance(self._slots[-1], tuple):
                return
        # If even the omission notice cannot fit, only mandatory blocks survive.
        end = len(self.content[-1]["text"])
        self._readback.append([len(self.content) - 1, end - len(text), end])

    def _render_reads(self, count, diagnostic, reserved):
        output = OutputBuffer()
        reads = 0
        # A published observation belongs to one exact text block. Keep
        # that identity across insertion of optional reads, including two
        # independent observations with identical text.
        retained = {}
        spans = self._readback[:self._readback_prefix]
        for index, slot in enumerate(self._slots):
            if isinstance(slot, tuple):
                # Merging text and fitting the final error can both edit the last block.
                # Each trial must leave the original receipts and image captions intact.
                block, merge_text = slot
                copy = dict(block)
                output.append(copy, merge_text)
                if not merge_text:
                    retained[id(copy)] = block
            elif reads < count:
                text = slot
                if reads + 1 == count < self._read_count:
                    text += "\n" + self.READ_OMITTED
                block = {"type": "text", "text": text}
                output.append(block, True)
                reads += 1
            else:
                if reads == 0:
                    output.append({"type": "text", "text": self.READ_OMITTED}, True)
                reads += 1
                continue
            if index in self._readback_slots:
                start = len(output.content[-1]["text"]) - len(block["text"])
                spans.append([len(output.content) - 1, start, start + self._readback_slots[index]])
        if not output.append_terminal_diagnostic(diagnostic, reserved=reserved):
            raise RuntimeError(self.LIMIT_ERROR)
        content = [
            retained.get(id(block), block) if block == retained.get(id(block)) else block
            for block in output.content
        ]
        return content, spans

    def final_content(self, diagnostic=None, *, metadata=None):
        """Fit automatic reads after reserving receipts, images, stdout and the final diagnostic."""
        reserved = OutputReservation()
        if self._slots is not None:
            content = self.fit_reads(diagnostic, metadata=metadata)
            if content is not None:
                return content
        if metadata is not None and diagnostic is None and self._readback:
            metadata["readback"] = self._readback
        if not self.append_terminal_diagnostic(diagnostic, reserved=reserved):
            self.reclaim_stdout_for_diagnostic(diagnostic, reserved)
            if metadata is not None and diagnostic is not None:
                metadata["terminalDiagnostic"] = diagnostic
        return self.content.copy()

    def fit_reads(self, diagnostic, *, metadata=None):
        if self._slots is None:
            return None
        reserved = OutputReservation()
        # Try all reads first. On overflow find a prefix that also fits the
        # omission notice using the same byte, separator and block accounting.
        best = None
        low, high = 0, self._read_count
        count = high
        while low <= high:
            try:
                best = self._render_reads(count, diagnostic, reserved)
            except RuntimeError:
                high = count - 1
            else:
                low = count + 1
            count = (low + high) // 2
        if best is None:
            return None
        content, spans = best
        if metadata is not None and diagnostic is None and spans:
            metadata["readback"] = spans
        return content


def is_output(value):
    return isinstance(value, dict) and (
        value.get("type") == "text"
        and isinstance(value.get("text"), str)
        or value.get("type") == "image"
        and value.get("mimeType") == "image/png"
        and isinstance(value.get("data"), str)
    )


class ObservationPresenter:
    def __init__(self, max_bytes=4 * 1024 * 1024, max_scopes=32):
        self._baselines, self._sources = DeliveredBaselineStore(max_bytes, max_scopes), WeakIdentityMap()
        self._next_source = 0

    def source_id(self, observation):
        id_ = self._sources.get(observation["source"])
        if id_ is None:
            self._next_source += 1
            id_ = self._next_source
            self._sources.set(observation["source"], id_)
        return id_

    def key(self, observation):
        """Keep distinct requested views pending, including explicit image output."""
        return dumps([self.source_id(observation), observation["scope"]])

    @staticmethod
    def trees(observation):
        document = observation.get("document")
        if isinstance(document, DisplayDocument):
            trees = [part for part in document.parts if isinstance(part, DisplayTree)]
            if trees and all(part.scope for part in trees):
                return trees
        return ()

    def tree_key(self, observation, tree):
        """Native session/instance/window/surface/subtree identity, never display text."""
        return dumps([self.source_id(observation), "native-tree", tree.scope])

    def invalidate(self, source=None):
        if source is None:
            self._baselines.invalidate()
            return
        source_id = self._sources.get(source)
        if source_id is not None:
            self._baselines.invalidate(source_id)

    def close(self):
        self._baselines.close()

    def prepare(self, observation, budget=None):
        """Prepare source chunks and small baseline drafts, without delivery authority.

        The actual diff is deliberately not retained here: pending captures may
        later be superseded or flushed in another valid combination. Complete
        compact nodes allow that decision without another full renderer after
        the originating SDK operation has ended.
        """
        control = Control(
            remaining=budget.remaining if budget is not None else None,
            cancelled=budget.cancelled if budget is not None else None,
            call_id=budget.operation_id if budget is not None else None,
        )

        def checkpoint():
            if budget is not None:
                budget.checkpoint()

        checkpoint()
        document = observation.get("document")
        prepared = (
            prepare_document(document, public_api=observation.get("publicApi", False), control=control)
            if isinstance(document, DisplayDocument)
            else None
        )
        if prepared is not None and any(
            isinstance(part, DisplayTree) and part.details for part in prepared.request.document.parts
        ):
            # Explicit diagnostics must also be complete before delivery. Normal
            # full reads request the compact tree and keep raw details deferred.
            format_document(
                prepared.request.document, prepared.snapshots, public_api=observation.get("publicApi", False)
            )
        checkpoint()
        baselines = []
        for value in self.baseline_inputs(observation, checkpoint=checkpoint):
            checkpoint()
            baselines.append(assemble_baseline().run(value, control))
        checkpoint()
        return dict(
            observation,
            presentationDraft=prepared,
            baselineDrafts=tuple(baselines),
            draftState=observation["state"],
            operationBudget=budget,
        )

    def text(self, observation, *, context=None):
        if "draftState" in observation and observation["draftState"] is not observation["state"]:
            raise ValueError("Prepared delivery belongs to another captured observation")
        trees = self.trees(observation)
        previous = self._baselines.get(self.key(observation)) if not trees else None
        if trees:
            baselines = [self._baselines.get(self.tree_key(observation, tree)) for tree in trees]
            retained = [baseline for baseline in baselines if baseline is not None]
            if retained:
                previous = {
                    "view": "window",
                    "document": ComparisonDocument(tuple(tree for b in retained for tree in b["document"].trees)),
                    "refs": {ref: target for b in retained for ref, target in b["refs"].items()},
                    "coverage": {
                        "parents": {
                            ref: parent
                            for b in retained
                            for ref, parent in (b.get("coverage") or {}).get("parents", {}).items()
                        },
                        "complete": tuple(
                            ref for b in retained for ref in (b.get("coverage") or {}).get("complete", ())
                        ),
                    },
                }
        selected = DeliverySelectionPipeline().run(DeliverySelection(observation, previous))
        if context is not None and trees:
            # Only producer-bound trees have an unambiguous delivery stream.
            # Keep raw session/surface IDs and application text inside the worker.
            token = token_hex(12)
            required = {}
            retained = []
            for i, baseline in enumerate(baselines):
                mode = selected.tree_modes[i] if i < len(selected.tree_modes) else "full"
                parent = None
                if mode != "full":
                    # An old client or a missing delivery stamp cannot prove
                    # the reference client has the predecessor. Leave a gap.
                    parent = (baseline or {}).get("historyId") or token_hex(12)
                    required[parent] = None
                retained.append(parent if mode == "unchanged" else token)
            context.update(id=token, mode=selected.mode, requires=list(required))
            if len(trees) > 1:
                # Internal only. Unchanged components preserve their own
                # parent, even when another window in this block changed.
                context["components"] = retained
        return selected.text

    def delivered(self, observation, *, context=None):
        if "baselineDrafts" in observation or context:
            if "baselineDrafts" in observation and observation["draftState"] is not observation["state"]:
                raise ValueError("Prepared baseline belongs to another captured observation")
            drafts = observation.get("baselineDrafts")
            if drafts is None:
                drafts = (assemble_baseline().run(value) for value in self.baseline_inputs(observation))
            for i, draft in enumerate(drafts):
                if context:
                    # Repeated unchanged replies do not form a chain of new
                    # dependencies. Retain the last substantive observation.
                    parents = context["requires"]
                    if "components" in context:
                        token = context["components"][i]
                    else:
                        token = parents[0] if context["mode"] == "unchanged" and len(parents) == 1 else context["id"]
                    size = draft.size + len(token)
                    draft = replace(draft, size=size, baseline={**draft.baseline, "bytes": size, "historyId": token})
                publish_observation(store=self).run(draft)
            return
        for value in self.baseline_inputs(observation):
            BaselinePublicationPipeline(self).run(value)

    def baseline_inputs(self, observation, *, checkpoint=None):
        """Describe exact comparison scopes without committing any of them."""
        trees = self.trees(observation)
        if not trees:
            yield BaselineInput(self.key(observation), observation)
            return
        for tree, offset in scoped_note_offsets(trees, checkpoint=checkpoint):
            refs = {ref: observation["refs"][ref] for ref in tree.prepared.snapshot.refs if ref in observation["refs"]}
            coverage = observation.get("coverage")
            component = dict(
                observation,
                document=DisplayDocument((tree,)),
                usedNoteLines=offset,
                refs=refs,
                coverage={
                    "parents": {ref: parent for ref, parent in coverage["parents"].items() if ref in refs},
                    "complete": tuple(ref for ref in coverage["complete"] if ref in refs),
                }
                if coverage is not None
                else None,
            )
            yield BaselineInput(self.tree_key(observation, tree), component)

    def publish_baseline(self, draft):
        baseline = {key: value for key, value in draft.baseline.items() if key != "source"}
        self._baselines.publish(draft.key, baseline)


class ObservationOutput:
    def __init__(self, presenter):
        self.presenter = presenter
        self._pending = {}

    def observe(self, observation):
        # App/Window aliases and tree/both views can describe the exact same
        # native components. Supersede only fully covered, unprinted captures;
        # a narrower view cannot erase a popup, retained image, gap or explicit
        # complete view. before-write/explicit-print boundaries still flush.
        incoming = {self.presenter.tree_key(observation, tree) for tree in self.presenter.trees(observation)}
        for previous_key, previous in tuple(self._pending.items()):
            if self.superseded(previous, observation, incoming):
                self._pending.pop(previous_key)
        key = self.presenter.key(observation)
        if observation.get("full"):
            key = key, id(observation.get("sourceState", observation["state"]))
        previous = self._pending.get(key)
        if previous is not None:
            # Same public scope is not proof that the new capture includes all
            # of its former native components (for example, a transient popup).
            old_key = key, id(previous.get("sourceState", previous["state"]))
            self._pending[old_key] = self._pending.pop(key)
        if key not in self._pending and len(self._pending) >= 32:
            raise RuntimeError(
                "Too many observation scopes in one call (limit: 32)."
            )
        # A replacement occupies its own acquisition position, after any
        # independently retained popup or menu captured in between.
        self._pending.pop(key, None)
        self._pending[key] = observation

    def superseded(self, previous, observation, incoming):
        trees = self.presenter.trees(previous)
        if previous.get("explicitRead") or previous.get("full") or previous["state"].get("preparation"):
            return False
        if previous.get("presentationGap") or observation.get("presentationGap"):
            return False
        data = observation_data(previous.get("sourceState", previous["state"]))
        current = observation_data(observation.get("sourceState", observation["state"]))
        ended = set()
        for item in (current or {}).get("presentations", ()):
            if item["state"] == "ended":
                ended.update(
                    (item["id"][0], source["instance"], source["window"], source["surface"])
                    for source in item["sources"] if source["window"] != item["host"]
                )
        # A repeated auxiliary gap need not preserve every intermediate
        # screenshot. Keep that exact gap in the replacement, and require
        # all prior content to remain covered or positively removed.
        if data is not None and (data["partial"] or data["gaps"]):
            missing_gaps = current is None or any(gap not in current["gaps"] for gap in data["gaps"])
            if missing_gaps:
                return False
        if any(item is not None and (item["partial"] or item["gaps"]) for item in (data, current)):
            # A later partial capture can omit previously complete content too.
            # Same tree identity is not proof that an unread child disappeared.
            ended_refs = set()
            for tree in trees:
                if len(tree.scope) >= 4 and tuple(tree.scope[:4]) in ended:
                    ended_refs.update(tree.prepared.snapshot.refs)
            if has_unconfirmed_missing(previous, observation, ended_refs):
                return False
        if trees:
            if not all(self.presenter.tree_key(previous, tree) in incoming
                       or len(tree.scope) >= 4 and tuple(tree.scope[:4]) in ended for tree in trees):
                return False
        elif self.presenter.key(previous) != self.presenter.key(observation) or previous["view"] != observation["view"]:
            return False
        png = previous["state"].get("screenshot")
        if png is None:
            return True
        replacement = observation["state"].get("screenshot")
        if replacement is png:
            return True
        # These are the exact domains proved when each capture was prepared.
        # Replacing a desktop sample may itself retire the preceding source;
        # that must not prevent removing its unshown automatic output slot.
        scope = previous["imageScope"] if "imageScope" in previous else image_output_scope(png)
        replacement_scope = (
            observation["imageScope"] if "imageScope" in observation
            else image_output_scope(replacement) if replacement is not None else None
        )
        if replacement is not None and scope is not None and replacement_scope == scope:
            return True
        if not ended or replacement is None:
            return False
        if scope is None or replacement_scope is None:
            return False
        # An ended attached menu can disappear from the current canvas. Keep
        # all still-relevant sources; a missing/unknown menu is never removal.
        if scope[0] != "window" or replacement_scope[0] != "window" or scope[1] != replacement_scope[1]:
            return False
        covered = {(replacement_scope[1], item[1], item[0], item[2]) for item in replacement_scope[2]}
        return all((scope[1], item[1], item[0], item[2]) in covered | ended for item in scope[2])

    @staticmethod
    def absent_transients(entries, last_write):
        """Reduce earlier automatic transient bodies only with a complete later app sample."""
        if len(entries) < 2 or last_write is None or not last_write["dispatched"]:
            return {}
        last = entries[-1]
        latest = last["observation"]
        if last["superseded"] or latest["write"] is not last_write or latest["source"] is not last_write["source"]:
            return {}
        if latest.get("presentationGap") or not any(
            entry["observation"].get("transientWindow") for entry in entries[:-1]
        ):
            return {}

        def complete(observation):
            data = observation_data(observation.get("sourceState", observation["state"]))
            directory = data["directory"] if data and data["content_available"] and not data["partial"] else None
            if (
                directory is None or directory.get("kind") != "surfaces"
                or directory.get("rootDiscoveryComplete") is not True
            ):
                return None
            if directory["stopReasons"] or data["gaps"]:
                return None
            if any(record["included"] and record["lifecycle"] == "observed" for record in data["window_coverage"]):
                return directory
            return None

        current = complete(latest)
        if current is None:
            return {}
        present = {item["window"] for item in current["surfaces"]}
        absent = {}
        for entry in entries[:-1]:
            observation = entry["observation"]
            transient = observation.get("transientWindow")
            write = observation["write"]
            if transient is None or entry["pinned"] or entry["superseded"]:
                continue
            if observation.get("presentationGap") or observation["state"].get("preparation"):
                continue
            if observation["source"] is not latest["source"] or write is last_write or write is None:
                continue
            if not write["dispatched"] or write["source"] is not observation["source"]:
                continue
            directory = complete(observation)
            identity, ref = transient
            if directory is None or identity.window in present:
                continue
            if (directory["session"], directory["application"]) != (current["session"], current["application"]):
                continue
            if directory["observed"]["completedAt"] < current["observed"]["startedAt"] and any(
                WindowIdentity.of(item) == identity for item in directory["surfaces"]
            ):
                absent[id(entry)] = ref
        return absent

    def invalidate(self, source):
        self.presenter.invalidate(source)
        return [
            self._pending.pop(key) for key, observation in tuple(self._pending.items())
            if observation["source"] is source
        ]

    def contains(self, state):
        """Match the captured object, never a rendered string or its contents."""
        return any(
            value.get("sourceState", value["state"]) is state or value["state"] is state
            for value in self._pending.values()
        )

    def take(self):
        observations = tuple(self._pending.values())
        self._pending.clear()
        return observations
