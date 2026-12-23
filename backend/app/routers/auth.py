"""Sign-up, sign-in, users, roles and organisation settings."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models as M
from ..common import as_dict, audit, get_or_404, scoped
from ..db import get_db
from ..security import (
    DEFAULT_ROLES,
    DUMMY_HASH,
    PERMISSIONS,
    Principal,
    current_user,
    hasher,
    issue_token,
    login_limit,
    permissions_of,
    require,
    verify_password,
)

router = APIRouter(prefix="/api")


class Register(BaseModel):
    organisation: str = Field(min_length=2, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role_id: int


class UserPatch(BaseModel):
    role_id: int | None = None
    active: bool | None = None


class RolePatch(BaseModel):
    permissions: list[str]


class OrgPatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=200)
    trn: str | None = Field(None, pattern=r"^(\d{15})?$")
    base_currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    vat_rate: Decimal | None = Field(None, ge=0, le=100)
    compare_incl_vat: bool | None = None
    match_auto: Decimal | None = Field(None, ge=0, le=1)
    match_review: Decimal | None = Field(None, ge=0, le=1)
    price_tolerance_pct: Decimal | None = Field(None, ge=0, le=100)
    qty_tolerance_pct: Decimal | None = Field(None, ge=0, le=100)
    max_advance_pct: Decimal | None = Field(None, ge=0, le=100)


def session_payload(db: Session, user: M.User) -> dict:
    return {
        "user": as_dict(user, role=db.get(M.Role, user.role_id).name),
        "organisation": as_dict(db.get(M.Organisation, user.org_id)),
        "permissions": sorted(permissions_of(db, user.role_id)),
    }


@router.post("/auth/register", status_code=201)
def register(body: Register, request: Request, db: Session = Depends(get_db)):
    login_limit.check(request, "register")
    email = body.email.lower()
    if db.scalar(select(M.User.id).where(M.User.email == email)):
        raise HTTPException(409, "That email address is already registered")
    org = M.Organisation(name=body.organisation)
    db.add(org)
    db.flush()
    roles = {}
    for name, perms in DEFAULT_ROLES.items():
        roles[name] = role = M.Role(org_id=org.id, name=name)
        db.add(role)
        db.flush()
        db.add_all(M.RolePermission(role_id=role.id, permission=p) for p in perms)
    user = M.User(
        org_id=org.id,
        email=email,
        name=body.name,
        password_hash=hasher.hash(body.password),
        role_id=roles["Administrator"].id,
    )
    db.add(user)
    db.flush()
    audit(db, org.id, user.id, "organisation.created", org)
    db.commit()
    return {"token": issue_token(user)} | session_payload(db, user)


@router.post("/auth/login")
def login(body: Login, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    login_limit.check(request, email, account=True)
    user = db.scalar(select(M.User).where(M.User.email == email))
    ok = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if not user or not ok or not user.active:
        raise HTTPException(401, "Email or password is incorrect")
    audit(db, user.org_id, user.id, "user.signed_in", user)
    db.commit()
    return {"token": issue_token(user)} | session_payload(db, user)


@router.get("/auth/me")
def me(p: Principal = Depends(current_user), db: Session = Depends(get_db)):
    return session_payload(db, p.user)


@router.get("/users")
def users(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    roles = {r.id: r.name for r in scoped(db, M.Role, p.org_id)}
    return [as_dict(u, role=roles[u.role_id]) for u in scoped(db, M.User, p.org_id)]


@router.post("/users", status_code=201)
def create_user(body: NewUser, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    get_or_404(db, M.Role, body.role_id, p.org_id)
    email = body.email.lower()
    if db.scalar(select(M.User.id).where(M.User.email == email)):
        raise HTTPException(409, "That email address is already registered")
    user = M.User(
        org_id=p.org_id,
        email=email,
        name=body.name,
        password_hash=hasher.hash(body.password),
        role_id=body.role_id,
    )
    db.add(user)
    db.flush()
    audit(db, p.org_id, p.user.id, "user.created", user, role_id=body.role_id)
    db.commit()
    return as_dict(user)


@router.patch("/users/{user_id}")
def update_user(
    user_id: int, body: UserPatch, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)
):
    user = get_or_404(db, M.User, user_id, p.org_id)
    if user.id == p.user.id:
        raise HTTPException(400, "You cannot change your own role or deactivate yourself")
    if body.role_id is not None:
        get_or_404(db, M.Role, body.role_id, p.org_id)
        user.role_id = body.role_id
    if body.active is not None:
        user.active = body.active
    audit(db, p.org_id, p.user.id, "user.updated", user, **body.model_dump(exclude_none=True))
    db.commit()
    return as_dict(user)


@router.get("/roles")
def roles(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    return [as_dict(r, permissions=sorted(permissions_of(db, r.id))) for r in scoped(db, M.Role, p.org_id)]


@router.put("/roles/{role_id}")
def update_role(
    role_id: int, body: RolePatch, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)
):
    role = get_or_404(db, M.Role, role_id, p.org_id)
    if role.name == "Administrator":
        raise HTTPException(400, "The Administrator role cannot be changed")
    if set(body.permissions) - set(PERMISSIONS):
        raise HTTPException(422, f"Permissions must be among {', '.join(PERMISSIONS)}")
    db.execute(delete(M.RolePermission).where(M.RolePermission.role_id == role.id))
    db.add_all(M.RolePermission(role_id=role.id, permission=x) for x in set(body.permissions))
    audit(db, p.org_id, p.user.id, "role.updated", role, permissions=sorted(body.permissions))
    db.commit()
    return as_dict(role, permissions=sorted(set(body.permissions)))


@router.patch("/organisation")
def update_org(body: OrgPatch, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    org = db.get(M.Organisation, p.org_id)
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is None and key != "trn":
            continue
        setattr(org, key, value)
    if org.match_review > org.match_auto:
        raise HTTPException(422, "The review threshold cannot exceed the automatic threshold")
    audit(db, p.org_id, p.user.id, "organisation.updated", org, **changes)
    db.commit()
    return as_dict(org)


@router.get("/audit")
def audit_log(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    names = {u.id: u.name for u in scoped(db, M.User, p.org_id)}
    events = scoped(db, M.AuditEvent, p.org_id, order=M.AuditEvent.id.desc())[:200]
    return [as_dict(e, user=names.get(e.user_id)) for e in events]
