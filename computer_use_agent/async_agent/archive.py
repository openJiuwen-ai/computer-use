"""Write optional public traces in request order without keeping old wire bodies in RAM."""

import asyncio
import gzip
import queue

from .common import pack


class Archive:
    def __init__(self, folder, log):
        self.folder, self.log = folder, log
        self.pending = queue.SimpleQueue()
        self.worker = asyncio.get_running_loop().run_in_executor(None, self._write)

    def seal(self, meta, body):
        # The transport discards hidden reasoning before we see the record.
        self.pending.put((meta.copy(), body))

    async def close(self, result):
        self.pending.put(None)
        await asyncio.shield(self.worker)
        # Calls are already compressed. Append one gzip member with the turn metadata.
        await asyncio.to_thread(self._finish, result)

    def _write(self):
        partial = self.folder / "session.json.gz.partial"
        waiting = {}
        cursor = 0
        with gzip.open(partial, "xb", compresslevel=1) as out:
            out.write(b'{"calls":[')
            while (item := self.pending.get()) is not None:
                meta, body = item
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

    def _finish(self, result):
        partial = self.folder / "session.json.gz.partial"
        with gzip.open(partial, "ab", compresslevel=1) as out:
            for key, value in dict(self.log, result=result).items():
                if key != "calls":
                    out.write(b"," + pack(key).encode() + b":" + pack(value).encode())
            out.write(b"}")
        partial.rename(self.folder / "session.json.gz")
