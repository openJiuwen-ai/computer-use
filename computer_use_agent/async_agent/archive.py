"""Write optional public traces in request order without keeping old wire bodies in RAM."""

import asyncio
import gzip
import queue
import shutil
import tempfile
import traceback
from pathlib import Path

from .common import pack


def failure_details(exc):
    """Capture the failing stage without serializing exception locals, HTTP headers or private responses."""
    frames = traceback.extract_tb(exc.__traceback__)
    result = {
        "type": type(exc).__name__,
        "frames": [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in frames],
    }
    if isinstance(exc, BaseExceptionGroup):
        result["errors"] = [failure_details(child) for child in exc.exceptions]
    return result


class Archive:
    def __init__(self, folder, log, *, executor=None):
        self.folder, self.log = folder, log
        self.pending = queue.SimpleQueue()
        self.seen = set()
        self.worker = asyncio.get_running_loop().run_in_executor(executor, self._write)

    def screen(self, checksum, image):
        # A follow-up may send only a server file ID. Keep the decision image
        # independently inspectable after the conversation's files expire.
        if not self.worker.done() and checksum not in self.seen:
            self.seen.add(checksum)
            self.pending.put(("screen", checksum, image))

    def request(self, meta, body):
        """Managed archives may checkpoint public requests before the first reply."""

    def seal(self, meta, body):
        # The transport discards hidden reasoning before we see the record.
        if not self.worker.done():
            self.pending.put(("call", meta.copy(), body))

    async def close(self, result):
        self.pending.put(None)
        await asyncio.shield(self.worker)
        # Calls are already compressed. Append one gzip member with the turn metadata.
        await asyncio.to_thread(self._finish, result)

    def _write(self):
        partial = self.folder / "session.json.gz.partial"
        waiting = {}
        cursor = 0
        with partial.open("xb") as dest, tempfile.TemporaryFile(dir=self.folder) as spool:
            with (
                gzip.GzipFile(fileobj=dest, mode="wb", compresslevel=1) as out,
                gzip.GzipFile(fileobj=spool, mode="wb", compresslevel=1) as screens,
            ):
                out.write(b'{"calls":[')
                screens.write(b',"screens":{')
                first = True
                for kind, meta, body in iter(self.pending.get, None):
                    if kind == "screen":
                        if not first:
                            screens.write(b",")
                        screens.write(pack(meta).encode() + b":" + pack(body).encode())
                        first = False
                        continue
                    waiting[meta["id"]] = (meta, body)
                    while cursor in waiting:
                        row, wire = waiting.pop(cursor)
                        row["body"] = wire.decode()
                        if cursor:
                            out.write(b",")
                        out.write(pack(row).encode())
                        cursor += 1
                if waiting:
                    raise ValueError("Missing call before a completed request")
                out.write(b"]")
                screens.write(b"}")
            spool.seek(0)
            shutil.copyfileobj(spool, dest)

    def _finish(self, result):
        partial = self.folder / "session.json.gz.partial"
        with gzip.open(partial, "ab", compresslevel=1) as out:
            for key, value in dict(self.log, result=result).items():
                if key != "calls":
                    out.write(b"," + pack(key).encode() + b":" + pack(value).encode())
            out.write(b"}")
        partial.rename(self.folder / "session.json.gz")
