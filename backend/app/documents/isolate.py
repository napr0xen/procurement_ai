"""Parse untrusted files in a child process with a time limit and a memory limit.

This bounds resources so a hostile file cannot stall or exhaust the API. It is not a security sandbox: the
child runs as the same user and sees the same files.
"""

import io
import multiprocessing
import os
import resource
import sys
import threading
import time

from ..config import settings
from . import layout, parse
from .layout import DocumentError

_OUT_OF_MEMORY = 86  # child exit code
# Children fork from a small single-threaded server that has the parsers imported: forking the API itself,
# which has threads, is unsafe, and spawning a fresh interpreter costs half a second per document.
_context = multiprocessing.get_context("forkserver")
_context.set_forkserver_preload(["app.documents.isolate"])
# Separate slots, so a queue of uploads never blocks someone looking at a page.
_ingest_slots = threading.BoundedSemaphore(settings.parse_workers)
_view_slot = threading.BoundedSemaphore(1)
VIEW_WAIT_SECONDS = 10


class ParserBusy(DocumentError):
    pass


def read_and_parse(data: bytes, mime: str):
    rows, pages, engine = layout.read(data, mime)
    return rows, pages, engine, parse.parse(rows)


def page_png(data: bytes, mime: str, page_no: int) -> bytes:
    out = io.BytesIO()
    layout.viewer_page(data, mime, page_no).save(out, "PNG")
    return out.getvalue()


def run(func, *args, interactive: bool = False):
    """func(*args) in a child process. Every failure surfaces as DocumentError.

    interactive: someone is waiting, so give up quickly instead of queueing."""
    slots, wait, timeout = (
        (_view_slot, VIEW_WAIT_SECONDS, settings.view_timeout_seconds)
        if interactive
        else (_ingest_slots, None, settings.parse_timeout_seconds)
    )
    if not slots.acquire(timeout=wait):
        raise ParserBusy("The document viewer is busy. Try again in a moment.")
    try:
        receiver, sender = _context.Pipe(duplex=False)
        child = _context.Process(
            target=_child, args=(sender, settings.parse_memory_mb, func, args), daemon=True
        )
        child.start()
        sender.close()  # so the pipe reports end-of-file if the child dies
        try:
            if not receiver.poll(timeout):
                raise DocumentError("The document took too long to process")
            try:
                ok, value = receiver.recv()
            except EOFError:
                child.join(5)
                reason = "needs too much memory" if child.exitcode == _OUT_OF_MEMORY else "stopped the parser"
                raise DocumentError(f"The document {reason}") from None
        finally:
            child.kill()
            child.join()
            receiver.close()
    finally:
        slots.release()
    if not ok:
        raise DocumentError(value)
    return value


def _child(sender, memory_mb: int, func, args) -> None:
    threading.Thread(target=_watch_memory, args=(memory_mb * 2**20,), daemon=True).start()
    try:
        sender.send((True, func(*args)))
    except DocumentError as e:
        sender.send((False, str(e)))
    except MemoryError:
        os._exit(_OUT_OF_MEMORY)
    except Exception as e:  # no traceback: it could quote the document
        sender.send((False, f"Could not read the file ({type(e).__name__})"))


def _watch_memory(limit: int) -> None:
    """Works on Linux and macOS; macOS does not enforce setrlimit for memory."""
    # shortcut: polled, so a very fast allocation can overshoot; cap the container's memory as well.
    while True:
        if _resident_bytes() > limit:
            os._exit(_OUT_OF_MEMORY)
        time.sleep(0.05)


def _resident_bytes() -> int:
    if sys.platform == "linux":
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * resource.getpagesize()
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS
