"""Stream conversation turns to one ordinary gzip JSON file while agents work."""

import asyncio
import gzip
import queue
import shutil
import tempfile

from .common import pack


class Archive:
    """One writer, no disk or compression on the observer's event loop."""

    def __init__(self, folder, log):
        self.folder, self.log = folder, log
        self.pending = queue.SimpleQueue()
        self.seen, self.finished = set(), set()
        self.calls = self.records = 0
        self.worker = asyncio.get_running_loop().run_in_executor(None, self._write)

    def screen(self, checksum, image):
        if checksum not in self.seen:
            self.seen.add(checksum)
            self.pending.put(("screens", checksum, image))

    def seal(self, cid):
        # Requests can finish in any order. Freeze only a contiguous prefix
        # of complete calls. Public records are immutable on append.
        self.finished.add(cid)
        calls, records = self.log["calls"], self.log["records"]
        start = self.calls
        while self.calls in self.finished:
            self.finished.remove(self.calls)
            self.calls += 1
        if start < self.calls:
            self.pending.put(("calls", start, calls[start : self.calls]))
        if self.records < len(records):
            self.pending.put(("records", self.records, records[self.records :]))
            self.records = len(records)

    async def close(self, result):
        # All producers have exited. A cancelled request may be unsealed.
        self.pending.put(("calls", self.calls, self.log["calls"][self.calls :]))
        self.pending.put(("records", self.records, self.log["records"][self.records :]))
        self.pending.put(("end", None, result))
        await asyncio.shield(self.worker)

    def _write(self):
        partial = self.folder / "session.json.gz.partial"
        with (
            partial.open("xb") as out,
            tempfile.TemporaryFile(dir=self.folder) as calls,
            tempfile.TemporaryFile(dir=self.folder) as records,
        ):
            # Concatenated gzip members decompress to one normal JSON object.
            # Images are already encoded. Write them directly to the destination.
            def stream(file):
                return gzip.GzipFile(filename="", mode="wb", fileobj=file, compresslevel=1, mtime=0)

            with (
                stream(out) as pictures,
                stream(calls) as models,
                stream(records) as blocks,
            ):
                pictures.write(b'{"screens":{')
                models.write(b',"calls":[')
                blocks.write(b',"records":[')
                first = True
                while True:
                    kind, key, data = self.pending.get()
                    if kind == "end":
                        result = data
                        break
                    if kind == "screens":
                        pictures.write((b"" if first else b",") + pack(key).encode() + b':"')
                        pictures.write(data.encode("ascii"))
                        pictures.write(b'"')
                        first = False
                    else:
                        dest = models if kind == "calls" else blocks
                        for i, row in enumerate(data, key):
                            if i:
                                dest.write(b",")
                            dest.write(pack(row).encode())
                pictures.write(b"}")
                models.write(b"]")
                blocks.write(b"]")
            for source in (calls, records):
                source.seek(0)
                shutil.copyfileobj(source, out, length=1024**2)
            with stream(out) as tail:
                for k, value in dict(self.log, result=result).items():
                    if k not in {"screens", "calls", "records"}:
                        tail.write(b"," + pack(k).encode() + b":" + pack(value).encode())
                tail.write(b"}")
        partial.rename(self.folder / "session.json.gz")
