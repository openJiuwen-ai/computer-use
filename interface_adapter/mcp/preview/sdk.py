"""Attach a read-only host viewer to one directly embedded Computer."""

import asyncio
from contextlib import asynccontextmanager

from .stream import PreviewStream
from .targets import PreviewTargets


async def _settle(operation):
    # Cancellation cannot withdraw a callback already queued on the SDK thread.
    # Finish this ownership transition before the caller can open another viewer.
    pending = asyncio.create_task(operation)
    try:
        await asyncio.shield(pending)
    except asyncio.CancelledError:
        while not pending.done():
            try:
                await asyncio.shield(pending)
            except asyncio.CancelledError:
                continue
        pending.result()
        raise


@asynccontextmanager
async def window_preview(computer):
    """Yield the preview feed. Open it before the first operation to follow that target."""
    loop = asyncio.get_running_loop()
    # The SDK owns the connection and executor. The viewer only borrows them for this subscription.
    # pylint: disable=protected-access
    executor = computer._executor
    connection = computer._controller.transport

    def configure(output):
        owner = executor.loop
        if owner is not None and not owner.is_closed():
            owner.call_soon_threadsafe(targets.configure, output)

    stream = PreviewStream(configure)
    targets = PreviewTargets(lambda token, application: loop.call_soon_threadsafe(stream.select, token, application))

    attached = False

    def attach():
        nonlocal attached
        if connection.preview_targets is not None:
            raise RuntimeError("This Computer already has a preview owner")
        connection.preview_targets = targets
        attached = True

    def detach():
        if connection.preview_targets is targets:
            connection.preview_targets = None
            targets.retired(connection)

    async def close():
        try:
            await stream.close()
        finally:
            try:
                await asyncio.to_thread(executor.call, detach)
            except RuntimeError:
                if not (executor._closing or executor._closed):
                    raise
                # Shutdown owns the transport and its native producer now.
                if connection.preview_targets is targets:
                    connection.preview_targets = None

    try:
        await _settle(asyncio.to_thread(executor.call, attach))
        yield stream
    finally:
        if attached:
            await _settle(close())
