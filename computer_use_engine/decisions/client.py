# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synchronous model conversations over the SDK's session executor."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from threading import Condition

from computer_use.client.execution import SessionExecutor, execution_scope

from .backend import DecisionsConfig, open_session
from .model import DecisionBackend, DecisionQuestion


@dataclass
class _Scope:
    pending: int = 0
    closed: bool = False


class _Session:
    def __init__(self, backend, resources):
        scope = _Scope()
        if isinstance(backend, _Session):
            with backend._admit():
                self._executor = backend._executor
                self._backend = self._executor.call(backend._backend.fork)
                self._scopes = (*backend._scopes, scope)
                self._condition = backend._condition
        else:
            self._executor = SessionExecutor()
            resources.callback(self._close_executor)
            context = open_session(backend)
            self._backend = self._executor.run(context.__aenter__)

            def close_context(*exc_info):
                with execution_scope(self._executor):
                    return self._executor.run(lambda: context.__aexit__(*exc_info))

            resources.push(close_context)
            self._scopes = (scope,)
            self._condition = Condition()
        resources.callback(self._retire)

    def _close_executor(self):
        # Host cancellation stops selections but must still allow owned cleanup.
        with execution_scope(self._executor):
            self._executor.close()

    @contextmanager
    def _admit(self):
        # Each owning scope drains only work using its conversation or a child.
        with self._condition:
            if any(scope.closed for scope in self._scopes):
                raise RuntimeError("Decisions session is closed")
            for scope in self._scopes:
                scope.pending += 1
        try:
            yield
        finally:
            with self._condition:
                for scope in self._scopes:
                    scope.pending -= 1
                self._condition.notify_all()

    def choose(self, request: DecisionQuestion) -> str:
        with self._admit():
            return self._executor.run(lambda: self._backend.choose(request))

    def choose_step(self, operation: DecisionQuestion, target: DecisionQuestion) -> tuple[str, str | None]:
        with self._admit():
            return self._executor.run(lambda: self._backend.choose_step(operation, target))

    def _retire(self):
        if self._executor.is_owner:
            raise RuntimeError("Synchronous close is unavailable on the session event loop")
        with self._condition:
            scope = self._scopes[-1]
            scope.closed = True
            self._condition.wait_for(lambda: scope.pending == 0)


@contextmanager
def connect(backend: DecisionsConfig | DecisionBackend) -> Iterator[DecisionBackend]:
    """Open a synchronous conversation, or borrow a custom synchronous backend.

    Opening a configured session again starts independent history on its connection.
    A child is usable within its parent context. Exit waits for admitted selections
    in that scope before reclaiming its resources.
    """
    if isinstance(backend, (DecisionsConfig, _Session)):
        with ExitStack() as resources:
            yield _Session(backend, resources)
    else:
        yield backend
