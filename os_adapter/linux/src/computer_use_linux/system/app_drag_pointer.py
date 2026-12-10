# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""XSendEvent for one original application receiver; never XTEST or pointer warping.

A directed event carries virtual root/client coordinates and button state in its
packet. It does not alter the server's pointer, focus, grabs or physical buttons.
Receipts establish dispatch only: clients may reject synthetic input.
"""

from itertools import pairwise
from queue import Empty, Queue
from threading import Event, Thread

from computer_use_linux.contracts.protocol import Failure, finite, require


class AppDragWitness:
    """Keep the original XID destroy history outside the killable input owner.

    The private connection is used by one daemon thread only. Its startup and
    checks are bounded for the caller even if the X server stops answering;
    an unknown witness never authorizes recovery to a fresh connection.
    """

    def __init__(self, route, *, connect=None):
        self.requests, self.closed = Queue(), Event()

        def run():
            desktop = None
            try:
                if connect is None:
                    from computer_use_linux.system.x11 import X11

                    desktop = X11(lambda _xid: None, allow_global_input=False)
                else:
                    desktop = connect()
                pointer = AppDragPointer(desktop, route)
                while not self.closed.is_set():
                    try:
                        reply = self.requests.get(timeout=0.05)
                    except Empty:
                        continue
                    try:
                        # A round trip ensures already-processed destruction
                        # reaches this surviving connection before checking.
                        desktop.d.sync()
                        pointer.validate()
                        reply.put(True)
                    except Failure as error:
                        reply.put(False if error.code == "stale_target" else error)
                    except Exception as error:  # noqa: BLE001 - cannot authorize recovery after witness loss
                        reply.put(error)
            except Exception as error:  # noqa: BLE001 - initialization is reported through the pending request
                self.requests.get().put(error)
            finally:
                if desktop is not None:
                    try:
                        desktop.close()
                    except Exception:  # noqa: BLE001, S110 - a read-only witness owns no input to release
                        pass

        Thread(target=run, name="x11-app-drag-witness", daemon=True).start()
        try:
            require(self.check(timeout=2), "Original App receiver was destroyed before press.", "stale_target")
        except BaseException:
            self.close()
            raise

    def check(self, *, timeout=0.5):
        reply = Queue(maxsize=1)
        self.requests.put(reply)
        try:
            result = reply.get(timeout=timeout)
        except Empty as error:
            raise Failure("Original App lifecycle witness did not answer.", "execution_unknown") from error
        if isinstance(result, BaseException):
            raise result
        return result

    def close(self):
        self.closed.set()


def receiver_route(desktop, window, point):
    """Resolve only descendants of the retained client window, ignoring occluders."""
    require(
        window.pid > 0 and bool(window.process_start),
        "App input needs the original window's process identity.",
        "input_unavailable",
    )
    current = desktop.native(window.key)
    receiver, chain = current, [current.id]
    selected_chain = list(chain)
    for _ in range(64):
        local = current.translate_coords(desktop.root, *point)
        attributes = current.get_attributes()
        if attributes.all_event_masks & desktop.xlib.ButtonPressMask:
            receiver, selected_chain = current, list(chain)
        child = local.child
        if not child or not hasattr(child, "id") or child.id == current.id:
            break
        current = child
        chain.append(current.id)
    else:
        raise Failure("App input child path exceeded its budget.", "input_unavailable")
    return {
        "window": window.key,
        "pid": window.pid,
        "start": window.process_start,
        "receiver": receiver.id,
        "chain": selected_chain,
        "point": list(point),
    }


class AppDragPointer:
    directed = True

    def __init__(self, desktop, route):
        self.desktop, self.route, self.xlib = desktop, route, desktop.xlib
        self.dead = set()
        self.armed = False
        self.packet_counts = {}
        self.release_dispatch = None
        # This is a private connection. Destroy notifications fence XID reuse
        # within the live owner even when the replacement has the same PID.
        desktop.retire = self.dead.add
        try:
            # A private directed connection needs only its retained chain,
            # not every top-level change on the user's desktop.
            desktop.root.change_attributes(event_mask=0)
            for xid in route["chain"]:
                window = desktop.native(xid)
                attributes = window.get_attributes()
                window.change_attributes(event_mask=attributes.your_event_mask | self.xlib.StructureNotifyMask)
            desktop.d.sync()
        except desktop.bad_window_error:
            self.dead.add(route["receiver"])

    def validate(self):
        d, route = self.desktop, self.route
        d.pump()
        while d.d.pending_events():
            d.pump()
        require(not self.dead.intersection(route["chain"]), "Original App receiver was destroyed.", "stale_target")
        try:
            live = d.info(route["window"])
            require(
                (live.pid, live.process_start) == (route["pid"], route["start"]),
                "Original App process changed.",
                "stale_target",
            )
            chain = route["chain"]
            for parent, child in pairwise(chain):
                require(
                    d.native(child).query_tree().parent.id == parent,
                    "Original App receiver left its window.",
                    "stale_target",
                )
            receiver = d.native(route["receiver"])
            receiver.get_attributes()
            return receiver
        except d.bad_window_error as error:
            raise Failure("Original App receiver no longer exists.", "stale_target") from error

    def pointer_preflight(self, _kind, points):
        receiver = self.validate()
        self._coordinates(receiver, points)

    def _coordinates(self, receiver, points):
        for point in points:
            for coordinate in point:
                finite(coordinate)
                require(-32768 <= coordinate <= 32767, "X11 event root coordinate is outside signed 16-bit range.")
            local = receiver.translate_coords(self.desktop.root, *map(round, point))
            require(
                -32768 <= local.x <= 32767 and -32768 <= local.y <= 32767,
                "X11 event client coordinate is outside signed 16-bit range.",
            )

    def require_idle_input(self):
        # Directed packets neither borrow nor mutate the physical input state.
        self.validate()

    def _packet(self, kind, detail, x, y, state):
        ending = kind in (self.xlib.ButtonRelease, self.xlib.LeaveNotify)
        try:
            receiver = self.validate()
            self._coordinates(receiver, ((x, y),))
            local = receiver.translate_coords(self.desktop.root, x, y)
        except Failure as error:
            if ending and error.code == "stale_target":
                return False  # End ownership without addressing a replacement.
            raise
        except self.desktop.bad_window_error:
            if ending:
                return False
            raise
        events, xlib = self.desktop.events, self.xlib
        event_type = {
            xlib.MotionNotify: events.MotionNotify,
            xlib.ButtonPress: events.ButtonPress,
            xlib.ButtonRelease: events.ButtonRelease,
            xlib.EnterNotify: events.EnterNotify,
            xlib.LeaveNotify: events.LeaveNotify,
        }[kind]
        crossing = kind in (xlib.EnterNotify, xlib.LeaveNotify)
        fields = (
            {"detail": xlib.NotifyAncestor, "mode": xlib.NotifyNormal, "flags": 2}
            if crossing else {"detail": detail, "same_screen": 1}
        )
        packet = event_type(
            time=xlib.CurrentTime,
            root=self.desktop.root,
            window=receiver,
            child=xlib.NONE,
            root_x=x,
            root_y=y,
            event_x=local.x,
            event_y=local.y,
            state=state,
            **fields,
        )
        failures = []
        before_send = getattr(self, "before_send", None)
        if before_send is not None:
            before_send(kind)
        receiver.send_event(
            packet, event_mask=0, propagate=False, onerror=lambda error, _request: failures.append(error)
        )
        self.desktop.d.sync()
        if failures:
            if ending and all(isinstance(error, self.desktop.bad_window_error) for error in failures):
                return False
            raise Failure(
                "XSendEvent did not confirm dispatch to the original receiver.", "execution_unknown", effect="possible"
            )
        self.packet_counts[kind] = self.packet_counts.get(kind, 0) + 1
        return True

    def release(self, point):
        """Release the original receiver and return its recorded dispatch state."""
        self._event(self.xlib.ButtonRelease, 1, *point)
        return self.release_dispatch

    def _event(self, kind, detail=0, x=0, y=0):
        xlib = self.xlib
        if kind == xlib.ButtonPress:
            # GTK's client-side windows route synthetic button events using
            # their local pointer window. Establish it without moving or
            # grabbing the system pointer, or claiming keyboard focus.
            self._packet(xlib.EnterNotify, 0, x, y, 0)
        release = kind == xlib.ButtonRelease
        sent = self._packet(kind, detail, x, y, xlib.Button1Mask if self.armed or release else 0)
        if kind == xlib.ButtonPress:
            self.armed = True
        elif release:
            # Preserve the confirmed UP even if the following Leave fails.
            # The owner journals UP before entry and cannot replay this pair.
            self.release_dispatch = "dispatched" if sent else "notDispatched"
            self.armed = False
            if sent:
                # Recovery also clears the original receiver's virtual hover;
                # disappearance is a known non-dispatch, never a new target.
                self._packet(xlib.LeaveNotify, 0, x, y, 0)
        return sent
