import uuid
from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as M
from .config import settings


def get_or_404(db: Session, model, obj_id: int, org_id: int):
    """The only way to load a tenant row by id. Another tenant's row is indistinguishable from none."""
    obj = db.scalar(select(model).where(model.id == obj_id, model.org_id == org_id))
    if obj is None:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def scoped(db: Session, model, org_id: int, *where, order=None) -> list:
    q = select(model).where(model.org_id == org_id, *where)
    return list(db.scalars(q.order_by(order if order is not None else model.id)))


def audit(db: Session, org_id: int, user_id: int | None, action: str, subject, **detail) -> None:
    db.add(
        M.AuditEvent(
            org_id=org_id,
            user_id=user_id,
            action=action,
            subject_type=type(subject).__name__,
            subject_id=subject.id,
            detail={k: str(v) if isinstance(v, Decimal) else v for k, v in detail.items()},
        )
    )


def as_dict(obj, **extra) -> dict:
    data = {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
    for secret in ("password_hash", "storage_key"):
        data.pop(secret, None)
    # Exact strings on the wire: the JSON encoder would otherwise turn money into floats.
    data = {k: format(v, "f") if isinstance(v, Decimal) else v for k, v in data.items()}
    return data | extra


class Storage:
    """Local disk. Swap this class for an object-storage one in production."""

    def __init__(self, root: Path):
        self.root = root

    def save(self, org_id: int, data: bytes) -> str:
        key = f"{org_id}/{uuid.uuid4().hex}"  # never derived from the client's filename
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def load(self, key: str) -> bytes:
        return (self.root / key).read_bytes()


storage = Storage(settings.storage_dir)
