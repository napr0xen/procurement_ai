import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as M
from .config import settings
from .db import get_db

hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)

PERMISSIONS = ("read", "procure", "approve", "finance", "admin")
# Seeded per organisation; administrators can edit them afterwards.
DEFAULT_ROLES = {
    "Administrator": PERMISSIONS,
    "Procurement officer": ("read", "procure"),
    "Approver": ("read", "approve"),
    "Finance": ("read", "finance"),
    "Viewer": ("read",),
}
DUMMY_HASH = hasher.hash("timing-equaliser")


def verify_password(hashed: str, password: str) -> bool:
    try:
        return hasher.verify(hashed, password)
    except (Argon2Error, ValueError):
        return False


def issue_token(user: M.User) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(user.id), "iat": now, "exp": now + timedelta(minutes=settings.token_minutes)},
        settings.secret_key,
        algorithm="HS256",
    )


@dataclass
class Principal:
    user: M.User
    permissions: frozenset[str]

    @property
    def org_id(self) -> int:
        return self.user.org_id


def permissions_of(db: Session, role_id: int) -> frozenset[str]:
    return frozenset(
        db.scalars(select(M.RolePermission.permission).where(M.RolePermission.role_id == role_id))
    )


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> Principal:
    if not creds:
        raise HTTPException(401, "Sign in required")
    try:
        user_id = int(jwt.decode(creds.credentials, settings.secret_key, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Session expired or invalid") from None
    user = db.get(M.User, user_id)
    # Looked up on every request so deactivation and role changes take effect immediately.
    if not user or not user.active:
        raise HTTPException(401, "Account is not active")
    return Principal(user, permissions_of(db, user.role_id))


def require(permission: str):
    def check(principal: Principal = Depends(current_user)) -> Principal:
        if permission not in principal.permissions:
            raise HTTPException(403, f"Your role does not have the '{permission}' permission")
        return principal

    return check


class RateLimit:
    """shortcut: in-process counter; move to a shared store when running more than one API process."""

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, request: Request, key: str, account: bool = False) -> None:
        """Limits address+key, the address across keys, and optionally the key across addresses."""
        ip = request.client.host if request.client else "-"
        limit = settings.login_attempts_per_minute
        limits = {f"{ip}|{key}": limit, f"{ip}|": limit * 5}
        if account:
            limits[f"|{key}"] = limit * 3
        now = time.monotonic()
        if len(self.hits) > 10_000:  # forget idle entries so made-up names cannot grow memory
            for name in [n for n, q in self.hits.items() if not q or now - q[-1] > 60]:
                del self.hits[name]
        for name, most in limits.items():
            bucket = self.hits[name]
            while bucket and now - bucket[0] > 60:
                bucket.popleft()
            if len(bucket) >= most:
                raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
        for name in limits:
            self.hits[name].append(now)


login_limit = RateLimit()
