import os
import time

import pytest

from app.config import settings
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
