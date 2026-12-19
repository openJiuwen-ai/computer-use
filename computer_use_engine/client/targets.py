# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Immutable destinations shared by scoped and explicit global input."""

from dataclasses import InitVar, dataclass, field, replace

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import ActOnElement, UIPointer
from computer_use.interaction.records import instance_state
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.ui.pipeline import input_image, note_pending_point_image, validate_image_delivery
from computer_use.native.contracts import Binding, Intent
from computer_use.visual.index import visual_frame_id

from .execution import on_session
from .parameters import point as validate_point
from .point_preview import PointPreview


@dataclass(frozen=True, eq=False, repr=False)
class Target:
    """A retained element or point in one delivered image.

    Obtain it from Element.target or Computer/App.point().
    It records a destination independently of the input transport. Capture
    coordinates remain bound to their original image when later reads arrive.
    """

    _controller: object = field(repr=False)
    _owner: object = field(repr=False)
    _binding: Binding = field(repr=False)
    _snapshot: object = field(default=None, repr=False)
    _point: tuple | None = field(default=None, repr=False)
    _image: object = field(default=None, repr=False)
    _preview: PointPreview | None = field(default=None, repr=False)
    _visual_center: tuple | None = field(default=None, repr=False)
    _desktop_displays: tuple = field(default=(), repr=False)
    _internal: InitVar[bool] = False

    @staticmethod
    def __post_init__(_internal):
        if not _internal:
            raise TypeError("Use Element.target or Computer/App.point() to obtain a Target")

    def __repr__(self):
        kind = "point" if self._point is not None else "element"
        return f"Target({kind})"

    def preview(self) -> bytearray:
        """Return a 3x crop with a crosshair at this screenshot point. MCP displays the PNG automatically."""
        if self._preview is None:
            raise local_failure("preview() requires a screenshot point from App.point() or Computer.point().")
        return self._preview.draw(getattr(self._executor, "point_preview_output", None))

    @property
    def _executor(self):
        # Public handles share their originating controller's session executor.
        # pylint: disable-next=protected-access
        return getattr(self._controller, "_executor", None)

    @on_session
    def at(self, point):
        """Return a point at these absolute pixels in the same delivered screenshot."""
        if self._preview is None:
            raise local_failure("at() requires a screenshot point from App.point() or Computer.point().")
        point = validate_point(point)
        if point == self._preview.point:
            return self
        preview = replace(self._preview, point=point)
        if self._image is not None:
            return _window_target(self._controller, self._owner, self._image, point, preview=preview)
        mapped = self._controller.desktop.map_point(self._desktop_displays, preview.coordinates, *point)
        target = replace(self, _point=mapped, _preview=preview, _internal=True)
        self._controller.interfaces.windows.retain_target_capture(target, self._binding.capture)
        return target

    def _window_ref_for(self, controller, instance):
        """Reuse a retained image's window within its originating application."""
        if self._image is None or self._controller is not controller:
            return None
        if self._owner is not None and instance_state(self._owner) is instance:
            return getattr(self._owner, "_window_ref", None)
        return None

    def _app_endpoint(self, instance):
        if self._snapshot is not None:
            if instance_state(self._owner) is not instance:
                raise local_failure("element target belongs to another App", "stale_target")
            return self._snapshot, self._image
        if self._image is None:
            raise local_failure("a desktop point requires a Computer input method")
        return self._point, self._image

    def _release_point(self, first_image, first_binding, first_point):
        last_image = self._image
        same_binding = self._binding == first_binding
        if first_image is None or last_image is None:
            same_capture = first_image is last_image and same_binding
        else:
            # A composite can bind different members. Resolve the release from the original press.
            same_capture = (
                last_image.png is first_image.png
                and last_image.delivered_coordinates == first_image.delivered_coordinates
                and (same_binding or first_image.pieces == last_image.pieces)
            )
        if self._point is None or not same_capture:
            raise local_failure("drag targets must use the same captured window or desktop image")
        if self._point == first_point:
            raise local_failure("drag start and end must differ")
        return self._point

    def _request(self, controller, intent, parameters, *, global_input, owner, end):
        scope = self._owner if owner is None else owner
        app_drag = intent == "drag" and owner is not None and not global_input
        if app_drag and (self._snapshot is not None or _is_element_target(end)):
            last = as_target(controller, end)
            instance = instance_state(owner)
            start, first_image = self._app_endpoint(instance)
            # The second endpoint validates its own original binding.
            # pylint: disable-next=protected-access
            finish, last_image = last._app_endpoint(instance)
            return UIPointer(scope, intent, (start, finish), parameters, image=first_image or last_image)
        if intent == "drag" and self._point is None:
            raise local_failure("drag requires two image point targets")
        if self._point is not None:
            positioned_key = intent == "key" and owner is not None and not global_input
            if intent not in ("click", "scroll", "drag") and not positioned_key:
                raise local_failure("an image point accepts pointer input; use App or Element for keyboard input")
            points = (self._point,)
            if end is not None:
                last = as_target(controller, end)
                # The release target compares its immutable capture with this press.
                # pylint: disable-next=protected-access
                points += (last._release_point(self._image, self._binding, self._point),)
            if self._image is not None:
                return UIPointer(scope, intent, points, parameters, global_input=global_input, image=self._image)
            if owner is not None:
                raise local_failure("a desktop point requires a Computer input method")
            coordinates = (
                {"fromX": points[0][0], "fromY": points[0][1], "toX": points[1][0], "toY": points[1][1]}
                if intent == "drag"
                else {"x": points[0][0], "y": points[0][1]}
            )
            return ExecuteAction(None, Intent(intent, dict(parameters, **coordinates), global_input), self._binding)
        if owner is not None:
            if intent not in ("click", "scroll") or parameters.get("pointerOnly"):
                raise local_failure("at expects image coordinates or a Target obtained from point()")
            if instance_state(owner) is not instance_state(self._owner):
                raise local_failure("element target belongs to another App", "stale_target")
        return ActOnElement(scope, self._snapshot, intent, parameters, global_input)


def _is_element_target(value):
    # Keep Target's storage internal to this module.
    # pylint: disable-next=protected-access
    return isinstance(value, Target) and value._snapshot is not None


def retained_window_ref(target, end, intent, controller, app):
    retained = target if isinstance(target, Target) else end
    if not isinstance(retained, Target):
        return None
    if intent == "drag" and _is_element_target(retained) and isinstance(end, Target):
        retained = end
    # The Target verifies the originating controller and application before supplying its window.
    # pylint: disable-next=protected-access
    return retained._window_ref_for(controller, instance_state(app))


def image_target(controller, owner, point):
    if owner is None:
        state, mapped, coordinates = controller.desktop.point(*point)
        ref = state["desktopRef"]
        target = Target(
            controller,
            None,
            Binding(state["binding"]["session"], None, None, None, capture=ref),
            _point=mapped,
            _preview=PointPreview.from_image(state["screenshot"], point, coordinates),
            _desktop_displays=tuple(state["observation"]["displays"]),
            _internal=True,
        )
        controller.interfaces.windows.retain_target_capture(target, ref)
        return target
    return _window_target(controller, owner, input_image(controller, owner, current=False), point)


def visual_target(controller, owner, element, index):
    """Project only through the exact canvas which provided this OCR region."""
    from computer_use.session.visual_continuation import visual_frame

    frame = visual_frame(index)
    binding = getattr(owner, "_window_identity", None)
    window = binding.root_window if binding is not None else None
    if frame is not None:
        image = frame.canvas(instance_state(owner), window, controller.adapters.image_delivery_epoch())
    else:
        image = input_image(controller, owner, current=False)
    # An alias or another fixed-window read can replace the delivered image
    # without changing the visual table stored on this particular App handle.
    if visual_frame_id(image.png) != element.frame_id:
        raise local_failure("visual reference belongs to a different delivered frame; read again", "stale_frame")
    coordinates = image.delivered_coordinates
    point = coordinates.delivered_point(element.center) if coordinates is not None else element.center
    return _window_target(controller, owner, image, point, visual=True, frame=frame)


def _window_target(controller, owner, image, point, *, visual=False, frame=None, preview=None):
    if frame is None or not frame.pending:
        image = replace(image)
    try:
        source, mappings = image.point_mappings(point)
    except ComputerUseError as error:
        if error.code == "invalid_request":
            note_pending_point_image(controller, owner, error, after=image.generation)
        raise
    # The front rectangle may be a transparent child. A visual reference
    # belongs to the member drawing this pixel, as in actual dispatch.
    piece, center = mappings[0], None
    if visual:
        if len(mappings) > 1:
            piece, center = image.hit(point)
        else:
            center = piece.native_point(source)
    if frame is not None and frame.pending:
        frame.register(image)
    target = Target(
        controller, owner, piece.image.target, _point=point, _image=image, _visual_center=center,
        _preview=preview or PointPreview.from_image(image.png, point, image.delivered_coordinates), _internal=True,
    )
    controller.interfaces.windows.retain_target_capture(target, *(piece.image.target.capture for piece in mappings))
    return target


def as_target(controller, value):
    # Import locally to keep the public handle definitions independent.
    from .computer import Element

    if isinstance(value, Element):
        # Internal conversion already runs on the session; do not re-enter the public property.
        # pylint: disable-next=protected-access
        value = Element._retain_target(value)
    if not isinstance(value, Target):
        raise local_failure("target expects an Element or retained Target")
    # This module owns Target creation and validates its retained session identity.
    # pylint: disable=protected-access
    if value._controller is not controller:
        raise local_failure("target belongs to another Computer session", "stale_target")
    # Explicit global input and drag endpoints can bypass the UI image pipeline.
    # Check only structured visual centers, never ordinary retained coordinates.
    if value._visual_center is not None:
        validate_image_delivery(controller.adapters, value._image)
    return value


def target_request(controller, value, intent, parameters, *, global_input=False, owner=None, end=None):
    target = as_target(controller, value)
    # Keep request construction internal to the retained Target implementation.
    # pylint: disable-next=protected-access
    return Target._request(target, controller, intent, parameters, global_input=global_input, owner=owner, end=end)
