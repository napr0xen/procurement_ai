import os
import time
from pathlib import Path

import pytest

from app.config import settings
from app.db import engine
from app.documents import isolate
from app.documents.layout import DocumentError


def _sleep():
    time.sleep(60)


def _allocate():
    block = b"x" * (600 * 2**20)  # written, so it is really resident
    time.sleep(5)
    return len(block)


def _crash():
    os._exit(3)


def _pid():
    return os.getpid()


def test_work_runs_in_another_process():
    assert isolate.run(_pid) != os.getpid()


@pytest.mark.parametrize(
    "work, setting, value, message",
    [
        (_sleep, "parse_timeout_seconds", 3, "too long"),
        (_allocate, "parse_memory_mb", 300, "too much memory"),
        (_crash, "parse_memory_mb", 2500, "stopped the parser"),
    ],
)
def test_a_runaway_parser_is_stopped(monkeypatch, work, setting, value, message):
    monkeypatch.setattr(settings, setting, value)
    started = time.monotonic()
    with pytest.raises(DocumentError, match=message):
        isolate.run(work)
    assert time.monotonic() - started < 20


def test_a_killed_parse_marks_the_document_failed(new_org, monkeypatch):
    monkeypatch.setattr(settings, "parse_timeout_seconds", 0.01)
    admin = new_org()
    doc = admin.upload("a.csv", b"QUOTATION\nDescription,Qty\nx,1\n")["id"]
    assert "too long" in admin.get(f"/documents/{doc}")["error"]


def test_a_page_view_gives_up_when_the_viewer_is_busy(new_org, monkeypatch):
    admin = new_org()
    pdf = (Path(__file__).parents[2] / "data/samples/quotation_gulf_tech.pdf").read_bytes()
    doc = admin.upload("q.pdf", pdf)["id"]
    monkeypatch.setattr(isolate, "VIEW_WAIT_SECONDS", 0.1)
    assert isolate._view_slot.acquire(timeout=1)
    try:
        admin.get(f"/documents/{doc}/pages/1", expect=503)
    finally:
        isolate._view_slot.release()
    admin.get(f"/documents/{doc}/pages/1")


def test_no_database_connection_is_held_while_parsing(new_org, monkeypatch):
    held, real = [], isolate.run

    def spy(*args, **kwargs):
        held.append(engine.pool.checkedout())
        return real(*args, **kwargs)

    admin = new_org()
    monkeypatch.setattr(isolate, "run", spy)
    doc = admin.upload("a.csv", b"QUOTATION\nDescription,Qty\nx,1\n")["id"]
    assert held == [0] and admin.get(f"/documents/{doc}")["status"] == "processed"
