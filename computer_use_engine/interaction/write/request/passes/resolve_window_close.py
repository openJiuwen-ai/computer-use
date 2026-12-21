# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Lower normal window close to its native mechanism inside the write boundary."""

from dataclasses import replace

from computer_use.diagnostics import local_failure
from computer_use.interaction.query.instances.scope import member_target, refresh, require_identity
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.native.contracts import Intent, Knowledge
from computer_use.native.query.window_close import close_control
from computer_use.native.scopes import FixedWindowUnconfirmed
from computer_use.pipeline import Contract, Effect, Pass
from computer_use.session.interfaces import WindowIdentity, WindowLifetime


def retained_close_root(controller, owner, target, identity, error):
    # pylint: disable-next=protected-access
    instance = owner._instance
    directory = error.directory
    if error.binding != target or directory is None:
        return None
    if (
        (directory["session"], directory["application"]) != (target.session, instance.selector)
        or controller.transport.session != target.session
        or controller.port.calls.retired
    ):
        return None
    if any((item["window"] == identity.window for item in directory["surfaces"])):
        return None
    evidence = instance.evidence.get(identity)
    if evidence is None or evidence.lifetime is WindowLifetime.RETIRED or evidence.membership is Knowledge.NO:
        return None
    if identity.window in instance.members:
        return None
    windows = controller.interfaces.windows
    ref = windows.reference(target.session, instance.selector, identity)
    # pylint: disable-next=protected-access
    if ref is None or ref != owner._window_ref:
        return None
    entry = windows.resolve(ref, target.session, application=instance.selector)
    return next(
        (member_target(instance, item) for item in entry.directory["surfaces"]
         if WindowIdentity.of(item) == identity and item["nativeWindow"] is True and item["node"] is not None),
        None,
    )


def create(*, controller):
    async def resolve(plan, _control):
        if plan.request.intent.kind != "closeWindow":
            return plan
        native, owner = controller.port, plan.request.owner
        platform = native.platform
        if platform not in ("macos", "windows"):
            raise local_failure("normal window close is unavailable on this platform", "input_unavailable")
        target = plan.request.target
        identity = WindowIdentity(target.root_window, target.surface, target.instance)
        if platform == "windows" and "nativeWindowCloseBinding" in native.capabilities:
            # A metadata-only window is sufficient. The driver revalidates this
            # lifetime next to its single WindowPattern or WM_CLOSE submission.
            require_identity(owner, identity)
            return replace(
                plan, target=replace(target, node=None), mechanism=Intent("action", {"action": "Window.Close"})
            )
        # Refresh only technical facts, retaining the original exact identity.
        # Neither the foreground window nor a modal child becomes the close target.
        # UIHandle exposes the separate instance catalogue to internal pipelines.
        # pylint: disable-next=protected-access
        instance = owner._instance
        previous = instance.evidence.get(identity)
        try:
            await refresh(controller, owner)
        except FixedWindowUnconfirmed as error:
            # An omitted live window can still expose its close button to
            # the native operation. A former scope exclusion cannot be
            # converted into permission by an incomplete refresh.
            if platform != "macos" or "nativeWindowCloseBinding" not in native.capabilities:
                raise
            if previous is None or previous.lifetime is WindowLifetime.RETIRED or previous.membership is Knowledge.NO:
                raise
            root = retained_close_root(controller, owner, target, identity, error)
            if root is None:
                raise
        else:
            require_identity(owner, identity, current=True)
            # pylint: disable-next=protected-access
            instance = owner._instance
            root = member_target(instance, instance.members[identity.window])
        if root.node is None:
            raise local_failure("the selected window has no accessible close control source", "input_unavailable")
        # Keep the requested window and intent for receipts and related observation.
        # The native action path checks WindowPattern on this exact root at dispatch.
        if platform == "windows":
            return replace(plan, target=root, mechanism=Intent("action", {"action": "Window.Close"}))
        async with native.calls.open(root, 30000) as lease:
            button = await close_control(native, lease.token, root, lease.remaining)
        bound = "nativeWindowCloseBinding" in native.capabilities
        recoverable = bound and "nativeWindowCloseRecovery" in native.capabilities
        parameters = {"windowCloseControl": True} if bound else {}
        if recoverable:
            parameters["windowCloseControlRecovery"] = True
        return replace(
            plan,
            target=button,
            mechanism=Intent("click", parameters),
            close_recovery_root=root if recoverable else None,
        )

    return resolve


stage = Pass.factory(
    name="ResolveWindowCloseControl",
    factory=create,
    contract=Contract(ActionPlan, ActionPlan, {Effect.QUERY, Effect.RESOURCE}),
)
