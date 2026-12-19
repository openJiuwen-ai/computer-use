# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only AT-SPI focus discovery shared by observation and input guards.

Returns native objects with live parent-path evidence. Events and Collection
matches are candidates, not permissions to input. Unrelated subtrees are no
longer traversed after narrowing to a focused branch. This helper has no
preparation, dispatch, retry, or persistent recipient-state ownership.
"""

from itertools import chain

from computer_use_linux.contracts.protocol import Failure, require


class _InitialProbeBudget(Failure):
    """Discovery exhausted its own node budget, not the request."""


class NativeFocusConflict(Failure):
    """Known independent native objects both claim current focus."""


class _SearchIncomplete(Exception):
    """The search of the window read as many objects as it may; the tree walk decides."""


class NativeFocusDiscovery:
    SEARCH_NODES = 1024
    # The search with the provider reads at most this many objects itself;
    # the provider answers for the subtrees below them.
    SEARCH_READS = 2048
    # A container that manages its descendants may report far more children
    # than it holds (a spreadsheet table reports up to 2**31 - 1 cells), and
    # each child read creates one in the provider. No search of the window,
    # by the provider or by the client, enters such a container with more
    # children than this while it is not focused. Only a control the caller
    # named has such containers read, SEARCH_NODES objects at most.
    # at-spi2-core 2.50 and later read at most the same number of children
    # of one object in a provider query.
    MANAGED_CHILDREN = 65536
    _TEXT_RECEIVER_ROLES = frozenset(("entry", "text", "password text"))

    def __init__(self, ax, root, ctx):
        self.ax, self.root, self.ctx = ax, root, ctx
        self.objects, self.search_seen = {}, set()
        self.candidate_seen, self.source = False, "tree"
        self._passed_over, self._named_read, self._named_left, self._named_rest = {}, set(), 0, iter(())

    def _key(self, obj):
        # GObject identity is native proxy identity. Keep every compared proxy
        # alive for this primitive: a released parent can otherwise be wrapped
        # again at a different address and look like an independent scope.
        key = self.ax.native_key(obj)
        self.objects[key] = obj
        return key

    def _hidden(self, obj, states=None):
        states = self._states(obj) if states is None else states
        return not (
            states.contains(self.ax.atspi.StateType.SHOWING) or states.contains(self.ax.atspi.StateType.VISIBLE)
        )

    def focus_path(self, obj):
        path = self._path(obj)
        # Providers may leave FOCUSED on children of a closed popup or hidden
        # panel. SHOWING includes ancestor visibility in the AT-SPI contract;
        # VISIBLE keeps potentially visible/partly occluded scopes available.
        return None if any(self._hidden(self.objects[key]) for key in path) else path

    def _call(self, name, obj, *args):
        return self.ax.call(getattr(self.ax.atspi.Accessible, name), obj, *args)

    def _states(self, obj):
        self.ax.live(obj)
        states = self._call("get_state_set", obj)
        require(states is not None, "The native keyboard recipient state is unavailable.", "input_unavailable")
        return states

    def is_focused(self, obj):
        return self._states(obj).contains(self.ax.atspi.StateType.FOCUSED)

    def text_receiver_terminal(self, obj):
        """Recognize the focused text control itself, not a focus container.

        Only a focused, editable text control can end the search without
        enumerating annotations. Composite and unclassified roles can expose
        the same Text interfaces while a descendant holds the keyboard focus.
        """
        try:
            if self._call("get_role_name", obj) not in self._TEXT_RECEIVER_ROLES:
                return False
            interfaces = self._call("get_interfaces", obj)
            if (
                not isinstance(interfaces, (list, tuple))
                or "Document" in interfaces
                or not any(interface in interfaces for interface in ("Text", "EditableText"))
            ):
                return False
            states = self._states(obj)
        except self.ax.glib.Error:
            # Missing optional endpoint evidence retains the bounded discovery
            # route; it never grants a receiver or suppresses request expiry.
            self.ctx.check()
            return False
        flags = self.ax.atspi.StateType
        read_only = getattr(flags, "READ_ONLY", None)
        return (
            states.contains(flags.FOCUSED)
            and states.contains(flags.EDITABLE)
            and not states.contains(flags.MANAGES_DESCENDANTS)
            and (read_only is None or not states.contains(read_only))
        )

    def _path(self, obj):
        root_key = self._key(self.root)
        keys, current = [], obj
        for _ in range(128):
            if current is None:
                break
            self.ax.live(current)
            key = self._key(current)
            if key in keys:
                break
            keys.append(key)
            if key == root_key:
                return tuple(keys)
            current = self._call("get_parent", current)
        raise Failure("The keyboard recipient no longer belongs to the original working window.", "stale_target")

    def _tolerated(self, error):
        """Raise a failure of the request itself; any other failure concerns one read only."""
        if isinstance(error, Failure) and error.code in ("cancelled", "deadline_exceeded"):
            raise error
        self.ax.ctx.check()

    def _try(self, read, *args):
        """Return what read returns, or None when the provider does not answer it."""
        try:
            return read(*args)
        except (Failure, self.ax.glib.Error) as error:
            self._tolerated(error)
            return None

    def _collection(self, named):
        if "Collection" not in self._call("get_interfaces", self.root):
            return None
        a = self.ax.atspi
        states = a.StateSet()
        states.add(a.StateType.FOCUSED)
        # The provider runs a query in its own process, in document order, and
        # continues after the client's call timeout. Asking for one match does
        # not bound it: the provider reads the children of every object on its
        # way, including each cell of a table that manages its descendants.
        # The query therefore also stops at the first container that manages
        # its descendants, and the search goes on from that container's place.
        states.add(a.StateType.MANAGES_DESCENDANTS)
        match = a.CollectionMatchType.ALL
        rule = a.MatchRule.new(states, a.CollectionMatchType.ANY, {}, match, [], match, [], match, False)
        found = None
        try:
            found = self._search(rule)
        except (_SearchIncomplete, Failure) as error:
            # The bounded tree walk decides, as when no object is focused.
            self._tolerated(error)
        self._named_rest = self._earlier(named, found)
        found = next(self._named_rest, found)
        # The result is a candidate; live state and scope still guard
        # delivery, and known independent focused objects remain conflicts.
        return [self.root] if found is None else [self.root, found]

    def _search(self, rule):
        """Return the first FOCUSED object of the window in document order, or None.

        One traversal from the window, depth first. For an object that has
        children, the provider answers for its whole subtree: nothing, a
        focused object, or the first container that manages its descendants.
        It is never asked for more than one match, so it reads the children
        of no such container by itself. The traversal goes on from that
        container's place: it asks about a container of at most
        MANAGED_CHILDREN children, passes over an oversized one, and reads
        what follows object by object. An object without children needs no
        query. When the place of a match cannot be read, the traversal reads
        the children of the object it asked about. A read that fails does
        not end the traversal, since the provider's own query on develop does
        not depend on it: an object is still asked about when what could be
        read shows that it is no oversized container, and is left unsearched
        otherwise. The traversal reads
        SEARCH_READS objects at most, those it reads to place a match
        included. The position is its own throughout: nothing is searched
        twice, and nothing is left for another search to resume.
        """
        focused, root_key = self.ax.atspi.StateType.FOCUSED, self._key(self.root)
        pending, reads = [iter((self.root,))], iter(range(self.SEARCH_READS))
        while pending:
            try:
                obj = next(pending[-1])
            except StopIteration:
                pending.pop()
                continue
            self._count(reads)
            states = self._try(self._states, obj)
            if states is not None:
                if self._hidden(obj, states):
                    continue
                if states.contains(focused) and self._key(obj) != root_key:
                    return obj
            count = self._try(self._child_count, obj)
            if count == 0 or self._passes_over(obj, states, count):
                continue
            match = self._first_match(obj, rule)
            if match is None:
                continue
            states = self._try(self._states, match)
            if states is not None and states.contains(focused):
                return match
            pending.extend(self._try(self._after, match, obj, reads) or [self._present(obj, count or 0, reads)])
        return None

    @staticmethod
    def _count(reads):
        if next(reads, None) is None:
            raise _SearchIncomplete()

    def _first_match(self, scope, rule):
        a = self.ax.atspi
        # Request the first match alone. The provider reads the children of a
        # match only to look for a further one.
        matches = self.ax.call(a.Collection.get_matches, scope, rule, a.CollectionSortOrder.CANONICAL, 1, True)
        require(
            matches is not None and len(matches) <= 1,
            "The native focused-object query is incomplete.",
            "input_unavailable",
        )
        return matches[0] if matches else None

    def _after(self, match, scope, reads):
        """Return what the traversal reads next for a provider's match below scope, or None.

        The match itself, then what follows it at each level up to scope, as
        iterators for the traversal's stack. None when the match is not found
        below scope: the traversal then reads the children of scope.
        """
        levels, obj, scope_key = [iter((match,))], match, self._key(scope)
        for _ in range(128):
            self._count(reads)
            place = self._place(obj, reads)
            if place is None:
                return None
            parent, index, count = place
            levels.append(self._present(parent, count, reads, index + 1))
            if self._key(parent) == scope_key:
                return levels[::-1]
            if self._hidden(parent):
                # Nothing below a hidden object is read, as in the tree walk.
                levels.clear()
            obj = parent
        return None

    def _place(self, obj, reads):
        """Return obj's parent, obj's index in it and the parent's child count, or None.

        The traversal goes on after this index, so the parent has to hold obj
        there. A toolkit can report another index: GTK 3 gives the content box
        of a dialog with a header bar index 0, where the header bar is. Going
        on after such an index reads siblings twice or passes over them. The
        place is then looked for among the parent's children, and each one
        read counts as an object the search reads. No place is read in a
        parent of more than MANAGED_CHILDREN children.
        """
        parent = self._call("get_parent", obj)
        count = None if parent is None else self._call("get_child_count", parent)
        # pylint: disable-next=unidiomatic-typecheck
        if type(count) is not int or not 0 < count <= self.MANAGED_CHILDREN:
            return None
        key, reported = self._key(obj), self._call("get_index_in_parent", obj)

        def holds(index):
            child = self._call("get_child_at_index", parent, index)
            return child is not None and self._key(child) == key

        # pylint: disable-next=unidiomatic-typecheck
        if type(reported) is int and 0 <= reported < count and holds(reported):
            return parent, reported, count
        for index in range(count):
            if index != reported:
                self._count(reads)
                if holds(index):
                    return parent, index, count
        return None

    def _passes_over(self, obj, states, count):
        """Record and report that a search of the window leaves obj unread.

        obj is then an unfocused container that manages more children than a
        search can read. Reading them would also keep the search from a
        receiver elsewhere. A control the caller named has them read. In the
        search with the provider, states or count are None when they cannot
        be read: an object that may then be such a container is left unread
        and is not recorded.
        """
        flags = self.ax.atspi.StateType
        if count is not None and count <= self.MANAGED_CHILDREN:
            return False
        if states is not None and not states.contains(flags.MANAGES_DESCENDANTS):
            return False
        if states is None or count is None:
            return True
        if states.contains(flags.FOCUSED):
            return False
        self._passed_over[self._key(obj)] = obj
        return True

    def _child_count(self, obj):
        count = self._call("get_child_count", obj)
        require(
            # Exact types preserve scalar validation and identity contracts.
            # pylint: disable-next=unidiomatic-typecheck
            type(count) is int and 0 <= count <= 2147483647,
            "The native focused-object search is incomplete.",
            "input_unavailable",
        )
        return count

    def _children(self, obj, count):
        for index in range(count):
            child = self._call("get_child_at_index", obj, index)
            require(child is not None, "The native focused-object search is incomplete.", "input_unavailable")
            yield child

    def _present(self, obj, count, reads, start=0):
        """The children of obj from start on that can be read, for the search with the provider.

        The search counts each child it is given. One that cannot be read is
        counted here, so that a parent of many such children does not keep
        the search past its bound.
        """
        for index in range(start, count):
            child = self._try(self._call, "get_child_at_index", obj, index)
            if child is None:
                self._count(reads)
            else:
                yield child

    def _earlier(self, named, found):
        """Yield the focused objects that the search passed over for a named control, before found.

        The search found no focused object before the containers it passed
        over, and found comes after them, like everything the search did not
        reach. A focused object inside them is therefore the first one of the
        window, the one the provider's query answers with on develop. They
        are read for a named control that they concern, unless found is known
        to be inside that control and so is its own receiver.
        """
        if named is None or not self._passed_over:
            return
        if found is not None and self._key(named) in (self._try(self._path, found) or ()):
            return
        yield from self._named(named, tuple(self._passed_over.values()))

    def _named(self, control, containers):
        """Yield the focused objects inside oversized containers that a search passed over, for a named control.

        A container inside the control is read, and the control itself when
        it lies inside the container: once each, and SEARCH_NODES objects at
        most for one discovery, in equal shares when several are read
        together. These reads add to a search of the window: when one ends
        or fails, the result is as it was without it.
        """
        targets = []
        for container in containers:
            key = self._key(container)
            if control is not None and key not in self._named_read:
                self._named_read.add(key)
                targets.extend(self._unfailing(self._target(control, container)))
        share = self._named_left // max(len(targets), 1)
        for target in targets:
            yield from self._unfailing(self._read(target, share))

    def _target(self, control, container):
        key = self._key(control)
        if key in self._path(container):
            yield self._children(container, self._child_count(container))
        elif self._key(container) in self._path(control):
            yield iter((control,))

    def _unfailing(self, objects):
        try:
            yield from objects
        except (Failure, self.ax.glib.Error) as error:
            self._tolerated(error)

    def _read(self, objects, share):
        focused, pending = self.ax.atspi.StateType.FOCUSED, [objects]
        while pending and share > 0:
            try:
                obj = next(pending[-1])
            except StopIteration:
                pending.pop()
                continue
            share, self._named_left = share - 1, self._named_left - 1
            # As in the search, one object that cannot be read does not end
            # the reading of the others.
            states = self._try(self._states, obj)
            if states is not None:
                if self._hidden(obj, states):
                    continue
                if states.contains(focused):
                    yield obj
            count = self._try(self._child_count, obj)
            if count:
                pending.append(self._children(obj, count))

    def _walk(self, root=None, named=None):
        pending, seen = [iter((self.root if root is None else root,))], set()
        while pending:
            try:
                obj = next(pending[-1])
            except StopIteration:
                pending.pop()
                continue
            key = self._key(obj)
            if key in seen:
                continue
            seen.add(key)
            self.search_seen.add(key)
            if len(self.search_seen) > self.SEARCH_NODES:
                raise _InitialProbeBudget(
                    "The native focused-object search exceeded its initial budget.", "input_unavailable"
                )
            states = self._states(obj)
            if self._hidden(obj, states):
                continue
            yield obj
            count = self._child_count(obj)
            if self._passes_over(obj, states, count):
                # A control the caller named has it read here, in its place.
                yield from self._named(named, (obj,))
                continue
            # Fetch one sibling only when it is needed. Prefetching every
            # child can exhaust the probe before yielding even its first
            # focused editor, despite stopping unrelated subtrees later.
            pending.append(self._children(obj, count))

    def discover(self, *, probe=False, subtree=None, terminal=None, addressed=None):
        """Return the current focused object and its path up to the window, or (None, ()).

        probe keeps searching when a focus event already names a candidate.
        subtree limits the search to one control. terminal ends it at a
        focused object that needs no look below it. addressed is the control
        the caller's input names, and subtree names one as well: the
        oversized containers that a search of the window passes over are read
        for it, so that the first focused object of the window is still found
        when it lies inside one.
        """
        candidates = {}
        root_key = self._key(self.root)
        named = subtree if addressed is None else addressed
        self._passed_over, self._named_read, self._named_left, self._named_rest = {}, set(), self.SEARCH_NODES, iter(())
        # Events are candidates, not state authority. A later notification
        # from an unfocused container must not erase the actual recipient.
        for event in reversed(tuple(getattr(self.ax, "focus_events", {}).values())):
            if self._key(event) == root_key:
                continue
            try:
                if self.is_focused(event):
                    path = self.focus_path(event)
                    if path is not None and self.is_focused(event):
                        candidates[self._key(event)] = event, path
                        self.candidate_seen = True
            except (Failure, self.ax.glib.Error):
                self.ax.ctx.check()
        if candidates and not probe:
            self.source = "event"
            return self._unique(candidates)
        if candidates:
            self._unique(candidates)  # Known independent focus is already a conflict.
        try:
            sources = None if subtree is not None else self._collection(named)
        except self.ax.glib.Error:
            self.ax.ctx.check()
            sources = None
        self.source = "tree" if sources is None else "collection"
        sources = self._walk(subtree, named) if sources is None else sources
        narrowed = set()
        try:
            while True:
                matched = False
                for obj in sources:
                    key = self._key(obj)
                    if key == root_key or not self.is_focused(obj):
                        continue
                    if key not in candidates:
                        try:
                            path = self.focus_path(obj)
                        except (Failure, self.ax.glib.Error) as error:
                            raise Failure(
                                "The focused candidate has no confirmed working-window path: " + str(error),
                                "stale_target"
                                if isinstance(error, Failure) and error.code == "stale_target"
                                else "input_unavailable",
                            ) from error
                        if path is None:
                            continue
                        candidates[key] = obj, path
                        self.candidate_seen = True
                    matched = True
                    if terminal is not None and terminal(obj):
                        # A query may have enough evidence at this focused
                        # object. Its descendants are not completeness gates.
                        # Retain every already known focused candidate when
                        # checking uniqueness, including descendant editors.
                        return self._unique(candidates)
                    if self.source == "tree" and key not in narrowed:
                        # Find the focused descendant as screen readers do,
                        # then narrow to that native subtree. Some toolkits
                        # mark both a focus scope and its actual editor; keep
                        # descending there, never resume the unrelated window
                        # census after a live recipient has been established.
                        narrowed.add(key)
                        sources = self._walk(obj, named)
                        break
                else:
                    if self.source == "collection" and not matched:
                        # A provider may return a retained focus in a closed
                        # popup as its first match. It is not the current
                        # recipient; use the same bounded, visibility-aware
                        # tree discovery rather than accepting that match.
                        # What was being read for a named control goes on first.
                        self.source, sources = "tree", chain(self._named_rest, self._walk(subtree, named))
                        continue
                    break
        except NativeFocusConflict:
            raise
        except (Failure, self.ax.glib.Error) as error:
            if candidates:
                raise Failure(
                    "The initial focused-object evidence became incomplete: " + str(error), "input_unavailable"
                ) from error
            raise
        # Some toolkits mark both a focus container and its descendant. Keep
        # the unique deepest live object only if every other candidate is on
        # its actual native parent chain; independent candidates are ambiguous.
        if not candidates:
            self.source = "x11"
        return self._unique(candidates)

    @staticmethod
    def _unique(candidates):
        deepest = [value for value in candidates.values() if set(candidates) <= set(value[1])]
        if candidates and len(deepest) != 1:
            raise NativeFocusConflict(
                "The window reports multiple independent keyboard recipients.", "input_unavailable"
            )
        return deepest[0] if deepest else (None, ())
