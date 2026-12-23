# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Translate one confirmed UI-image gesture to one retained native capture."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.interaction.query.instances.membership import native_retained_input, retained_root
from computer_use.interaction.query.instances.scope import refresh_element_scope, refresh_input_scope, validate_session
from computer_use.interaction.records import instance_state
from computer_use.interaction.requests import ExecuteAction
from computer_use.native.contracts import Intent, Knowledge
from computer_use.native.scopes import window_binding
from computer_use.native.transport import encode_target
from computer_use.session.interfaces import WindowIdentity, WindowLifetime
from computer_use.session.surface_content import display_host
from computer_use.session.windows import WindowReferences

if TYPE_CHECKING:
    from computer_use.interaction.controller import SessionController
    from computer_use.interaction.records import ElementSnapshot, UIHandle
    from computer_use.pipeline.core import Control, Step
    from computer_use.protocol.records import Record
    from computer_use.types import ActionResult, Point


from .membership import capture_membership


def note_pending_point_image(controller, ui, error, *, after=None):
    """Retain an exact pending image for delivery feedback only."""
    binding = getattr(ui, "_window_identity", None)
    if binding is None or not controller.adapters.image_delivery_required():
        return
    # UIHandle exposes the separate instance catalogue to internal pipelines.
    # pylint: disable-next=protected-access
    state = ui._instance
    identity = WindowIdentity(binding.root_window, binding.surface, binding.instance)
    pending = state.sampled_window_images.get(identity)
    if pending is None or pending.delivered is not None:
        return
    if after is not None and pending.generation <= after:
        return
    ref = next((ref for ref, window in state.windows.items() if window == identity.window), None)
    if ref is not None:
        # Host-only failure metadata retains exact pending pixels for delivery feedback.
        # pylint: disable-next=protected-access
        error._pending_point_image = (pending.png, ref)


def input_image(controller, ui, image=None, *, current=True):
    """Resolve and validate one delivered canvas without reading the desktop."""
    if current:
        validate_session(controller, ui)
    if image is None:
        # UIHandle keeps the fixed observation scope separate from App state.
        # pylint: disable-next=protected-access
        fixed_window = ui._anchor is not None
        # UIHandle exposes the separate instance catalogue to internal pipelines.
        # pylint: disable-next=protected-access
        instance = ui._instance
        image = WindowReferences.delivered_image(instance, ui) if fixed_window else instance.delivered_image
    image_invalid = image is not None and current and (
        image.expired or hashlib.sha256(image.png).digest() != image.digest
    )
    if image is None or image_invalid:
        error = local_failure("this UI has no current image mapping", "snapshot_expired")
        if image is None and not current:
            note_pending_point_image(controller, ui, error)
        raise error
    if current:
        validate_image_delivery(controller.adapters, image)
    return image


def validate_image_delivery(adapters, image):
    """Allow a private visual center inside the script that received its table."""
    if not adapters.image_delivery_required():
        return
    epoch = adapters.image_delivery_epoch()
    if image.delivered != epoch:
        from computer_use.session.visual_continuation import script_visual_target

        if not script_visual_target(image, epoch):
            raise local_failure("this image has not been delivered to the model", "input_unavailable")


class InterfacePointerPipeline:
    """Execute a gesture in an App or Window screenshot's coordinate space.

    Check the delivered image and current window membership, then map the gesture
    to its captured native member window. Native dispatch validates the original
    map against current geometry, then returns that window's action result.

    Attributes:
        controller: Supplies current UI membership and captured windows.
        write: Shared action flow composed after coordinate validation.
    """

    def __init__(self, controller: SessionController, write: Step[ExecuteAction, ActionResult]) -> None:
        self.controller = controller
        self.write = write

    async def run(
        self,
        ui: UIHandle,
        intent: str,
        points: tuple[Point | ElementSnapshot, ...],
        options: Record,
        control: Control,
        *,
        global_input=False,
        image=None,
        observe=True,
    ) -> ActionResult:
        """Validate the delivered image mapping and execute the gesture on its native window.

        Args:
            ui: App or Window whose current image defines the coordinate space.
            intent: Pointer operation, such as click or drag.
            points: Gesture points in delivered-image pixels, from the top-left origin.
            options: Mouse button, click count, and other validated gesture options.
            control: Parent execution metadata passed to the write child.

        Returns:
            The action receipt for the mapped member window.
        """
        elements = tuple(point for point in points if isinstance(point, dict)) if intent == "drag" else ()
        if elements and (global_input or self.controller.port.platform not in ("macos", "windows")):
            raise local_failure("element drag endpoints are unavailable on this platform", "unsupported_operation")
        if len(elements) == 2:
            start, end = elements
            if start["binding"] == end["binding"]:
                raise local_failure("drag start and end must differ")
            await refresh_element_scope(self.controller, ui, elements, start["binding"])
            parameters = {"from": {"element": encode_target(start["binding"])},
                          "to": {"element": encode_target(end["binding"])}}
            return await self.write.arun(ExecuteAction(ui, Intent(intent, parameters), start["binding"]), control)

        using_current_image = image is None
        image = input_image(self.controller, ui, image)
        if elements:
            element, = elements
            piece, parameters = self._mixed_drag(image, points, element)
        elif intent == "drag" and not global_input and self.controller.port.platform in ("macos", "windows"):
            # The press selects this window. Releasing inside it does not select a new receiver.
            press = image.hit(points[0])
            mapped = (press, image.hit(points[1], drag_source=press[0]))
        else:
            mapped = tuple(image.hit(point) for point in points)
        if not elements:
            piece = mapped[0][0]
            if any(other.window != piece.window for other, point in mapped):
                raise local_failure(
                    "a UI drag must start and end in one captured member window",
                    "unsupported_operation",
                )
        # When a drag uses both pictures and nodes, native admission can resolve a
        # catalogue gap only for endpoints pinned to the very same original window.
        target = piece.image.target
        check_native_member = not global_input and intent in ("click", "drag", "scroll", "key") and all(
            window_binding(snapshot["binding"]) == window_binding(target) for snapshot in elements
        )
        if elements:
            directory = (
                await refresh_element_scope(self.controller, ui, elements, target) or instance_state(ui).directory
            )
        elif check_native_member and self._fixed_image(ui, image, piece, intent):
            # Native input checks this exact capture, live window and modality.
            # No other member can replace the explicitly addressed window.
            directory = instance_state(ui).directory
        else:
            directory = await refresh_input_scope(
                self.controller, ui, root=window_binding(target) if check_native_member else None, accessibility=False,
                accepts_directory=lambda facts: self._retained_native_root(ui, piece, facts),
            )
        membership = capture_membership(image, ui, piece.window)
        if membership is not Knowledge.YES and check_native_member and self._retained_native_root(ui, piece, directory):
            membership = Knowledge.YES
        if membership is Knowledge.UNKNOWN:
            raise local_failure("the captured window's current scope is unconfirmed", "observation_incomplete")
        if membership is Knowledge.NO:
            # Only authoritative retirement invalidates an entire single-member canvas.
            identity = WindowIdentity(target.root_window, target.surface, target.instance)
            evidence = instance_state(ui).evidence.get(identity)
            retired = evidence is not None and evidence.lifetime is WindowLifetime.RETIRED
            if using_current_image and retired and not any(
                other.scope_confirmed and other.window != piece.window for other in image.pieces
            ):
                image.expired = True
            raise local_failure("the original window binding changed", "snapshot_expired")
        if not elements and intent == "drag":
            start, end = mapped[0][1], mapped[1][1]
            parameters = {"fromX": start[0], "fromY": start[1], "toX": end[0], "toY": end[1]}
        elif not elements:
            x, y = mapped[0][1]
            # The selected primitive is still a key. Location is preparation on this exact capture.
            parameters = dict(at={"x": x, "y": y}, **options) if intent == "key" else dict(x=x, y=y, **options)
        # The model may have received the popup pixels under its document's
        # public alias. Carry that captured display identity to the receipt,
        # independently of the physical popup binding used for every input.
        captured = {identity.window: identity for identity in image.identities}
        hosts = dict(image.content_hosts)
        host = display_host({key: {"content": {"host": hosts.get(key)}} for key in captured}, piece.window)
        display_window = captured.get(host) if host != piece.window else None
        return await self.write.arun(
            ExecuteAction(ui, Intent(intent, parameters, global_input), piece.image.target,
                          display_window=display_window, observe=observe), control
        )

    @staticmethod
    def _mixed_drag(image, points, element):
        binding = window_binding(element["binding"])
        locator = {"element": encode_target(element["binding"])}
        if points[0] is element:
            # The retained element establishes the pressed member. The release
            # cannot borrow another member from the same composed image.
            candidates = [
                piece for piece in image.pieces
                if piece.scope_confirmed and window_binding(piece.image.target) == binding
            ]
            if not candidates:
                host = dict(image.shared_pixels).get(binding.root_window)
                candidates = [
                    piece for piece in image.pieces
                    if piece.scope_confirmed and (piece.window == host or len(image.pieces) == 1)
                ]
            if len(candidates) != 1:
                raise local_failure("the original element has no confirmed captured window", "snapshot_expired")
            source, = candidates
            piece, (x, y) = image.hit(points[1], drag_source=source)
            if piece is not source:
                raise local_failure(
                    "a UI drag must start and end in one captured member window", "unsupported_operation"
                )
            parameters = {"from": locator, "to": {"x": x, "y": y}}
        else:
            piece, (x, y) = image.hit(points[0])
            # Native resolution joins the image member and the retained AX
            # release to one physical window. Logical surfaces may differ.
            parameters = {"from": {"x": x, "y": y}, "to": locator}
        return piece, parameters

    def _fixed_image(self, ui, image, piece, intent):
        """No fresh directory selection is needed for one proved, explicitly bound image."""
        target = piece.image.target
        if len(image.pieces) != 1 or window_binding(target) != getattr(ui, "_window_identity", None):
            return False
        if not piece.scope_confirmed:
            return False
        instance = instance_state(ui)
        current = instance.members.get(piece.window)
        if current is None or not current["nativeWindow"]:
            return False
        if not native_retained_input(self.controller.transport) and not (
            intent == "key" and current["kind"] == "window" and current["parentState"] == "none"
            and current["modal"] is False
        ):
            return False
        evidence = instance.evidence.get(WindowIdentity.of(current))
        return (
            evidence is not None and evidence.membership is Knowledge.YES
            and self._retained_native_root(ui, piece, instance.directory)
        )

    def _retained_native_root(self, ui, piece, directory):
        """Let the native operation check a captured root omitted or incompletely described by the catalogue."""
        target = piece.image.target
        if directory is None or target.session != directory["session"]:
            return False
        if target.root_window != piece.window or not retained_root(ui, target):
            return False
        identity = WindowIdentity(target.root_window, target.surface, target.instance)
        current = next((item for item in directory["surfaces"] if item["window"] == piece.window), None)
        if current is not None:
            return WindowIdentity.of(current) == identity and current["nativeWindow"]
        # image.hit already chose the actual visible source at the addressed pixel.
        # The retained native window still has to admit this exact capture before dispatch.
        windows = self.controller.interfaces.windows
        ref = windows.reference(target.session, directory["application"], identity)
        if ref is None:
            return False
        original = windows.resolve(ref, target.session, application=directory["application"])
        return any(
            item["nativeWindow"] and WindowIdentity.of(item) == identity for item in original.directory["surfaces"]
        )
