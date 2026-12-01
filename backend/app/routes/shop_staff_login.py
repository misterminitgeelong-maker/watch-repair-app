"""Simple sign-in for shop staff: shop number + registered mobile + texted code.

Minit shop staff are non-technical. A printed QR at the till opens the sign-in
page with the shop number filled in; they type their mobile, get a 6-digit code
by SMS (from the one shared Twilio number) and are signed in for 30 days.

The shop number alone never opens an account. A code is only ever sent to a
mobile the Support office registered for that shop (up to six per shop), and
the response to "send me a code" is identical whether or not the number is
registered, so the endpoint can't be used to find out who works where.

The existing owner invite link and email + password sign-in are untouched.
"""
import csv
import hashlib
import hmac
import io
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from ..config import settings
from ..database import unscoped_session
from ..dependencies import AuthContext, invalidate_auth_cache, require_owner
from ..limiter import limiter, public_read_limit
from ..models import (
    ParentAccountEventLog,
    RefreshSession,
    ShopStaffJoinApprover,
    ShopStaffJoinRequest,
    ShopStaffOtp,
    ShopStaffPhone,
    Tenant,
    TenantEventLog,
    TokenResponse,
    User,
)
from ..phone_utils import normalize_phone
from ..refresh_cookie import deliver_tokens
from ..security import hash_password
from ..shop_number import normalize_shop_number
from ..upload_limits import read_upload_capped
from .auth import _issue_session_tokens
from .parent_accounts import _parent_for_write, _tenant_linked_to_parent

public_router = APIRouter(prefix="/v1/public/shop-login", tags=["shop-staff-login"])
hq_router = APIRouter(prefix="/v1/parent-accounts/me", tags=["shop-staff-login"])

SESSION_DAYS = 30
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
#: Codes a single registered mobile can be sent per hour.
OTP_MAX_PER_PHONE_PER_HOUR = 4
#: Wrong codes (across all codes) before the number is locked.
LOCKOUT_AFTER_FAILURES = 10
LOCKOUT_MINUTES = 30
MAX_PHONES_PER_SHOP = 6
JOIN_REQUEST_HOURS = 24
JOIN_MAX_PENDING_PER_SHOP = 3
STAFF_ROLE = "tech"
MAX_IMPORT_BYTES = 1024 * 1024

def _request_limit() -> str:
    return settings.rate_limit_public_test if settings.app_env == "test" else "6/minute"


def _verify_limit() -> str:
    return settings.rate_limit_public_test if settings.app_env == "test" else "10/minute"


_SENT = {"sent": True, "expires_minutes": OTP_TTL_MINUTES}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _hash_code(staff_phone_id: UUID, code: str) -> str:
    return hmac.new(
        settings.jwt_secret.encode(), f"shop-staff:{staff_phone_id}:{code}".encode(), hashlib.sha256
    ).hexdigest()


def _tenants_for_shop_number(session: Session, shop_number: str) -> list[Tenant]:
    number = normalize_shop_number(shop_number)
    if not number:
        return []
    return list(
        session.exec(select(Tenant).where(Tenant.shop_number == number).where(Tenant.is_active))  # type: ignore[arg-type]
    )


def _find_staff_phone(session: Session, shop_number: str, mobile: str) -> tuple[Tenant, ShopStaffPhone] | None:
    """The registered (shop, mobile) pair, or None. Never raises, so callers can
    answer identically whether or not it exists."""
    phone = normalize_phone(mobile)
    if not phone:
        return None
    for tenant in _tenants_for_shop_number(session, shop_number):
        row = session.exec(
            select(ShopStaffPhone)
            .where(ShopStaffPhone.tenant_id == tenant.id)
            .where(ShopStaffPhone.phone == phone)
            .where(ShopStaffPhone.is_active)
        ).first()
        if row is not None:
            return tenant, row
    return None


def _ensure_staff_user(session: Session, tenant: Tenant, row: ShopStaffPhone) -> User:
    """The login behind a registered mobile. One per person so bookings show who
    made them. It has no usable password; the texted code is the only way in."""
    user = session.get(User, row.user_id) if row.user_id else None
    if user is not None:
        changed = False
        if user.full_name != row.full_name:
            user.full_name, changed = row.full_name, True
        if not user.is_active:
            user.is_active, changed = True, True
        if changed:
            session.add(user)
        return user
    user = User(
        tenant_id=tenant.id,
        email=f"staff-{row.id.hex}@shop-staff.invalid",
        full_name=row.full_name,
        role=STAFF_ROLE,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        mobile=row.phone,
    )
    session.add(user)
    session.flush()
    row.user_id = user.id
    session.add(row)
    return user


def _cut_off_staff_user(session: Session, row: ShopStaffPhone) -> None:
    """Sign a removed person out everywhere and stop their login working."""
    if not row.user_id:
        return
    user = session.get(User, row.user_id)
    if user is None:
        return
    user.is_active = False
    session.add(user)
    now = _now()
    for rs in session.exec(
        select(RefreshSession).where(RefreshSession.user_id == user.id).where(RefreshSession.revoked_at.is_(None))  # type: ignore[union-attr]
    ).all():
        rs.revoked_at = now
        session.add(rs)


# ---------------------------------------------------------------------------
# public: sign in
# ---------------------------------------------------------------------------

class ShopInfoOut(BaseModel):
    shop_number: str
    shop_name: str


class RequestCodeBody(BaseModel):
    shop_number: str = Field(..., min_length=1, max_length=20)
    mobile: str = Field(..., min_length=6, max_length=40)


class VerifyCodeBody(RequestCodeBody):
    code: str = Field(..., min_length=4, max_length=12)


@public_router.get("/shop/{shop_number}", response_model=ShopInfoOut)
@limiter.limit(public_read_limit)
def shop_for_sign_in(request: Request, shop_number: str, session: Session = Depends(unscoped_session)):
    """Shop name for the sign-in page the till QR opens. Only shops that have
    staff mobiles registered answer; the name is the shop's public trading name."""
    for tenant in _tenants_for_shop_number(session, shop_number):
        has_staff = session.exec(
            select(ShopStaffPhone.id).where(ShopStaffPhone.tenant_id == tenant.id).where(ShopStaffPhone.is_active)
        ).first()
        if has_staff:
            return ShopInfoOut(shop_number=tenant.shop_number or shop_number, shop_name=tenant.name)
    raise HTTPException(status_code=404, detail="We can't find that shop. Check the number on the poster.")


@public_router.post("/request-code")
@limiter.limit(_request_limit)
def request_code(request: Request, body: RequestCodeBody, session: Session = Depends(unscoped_session)):
    """Text a code to a registered mobile. Always answers the same, so it can't be
    used to learn which numbers are registered."""
    found = _find_staff_phone(session, body.shop_number, body.mobile)
    if found is None:
        return _SENT
    tenant, row = found
    now = _now()
    locked = _aware(row.locked_until)
    if locked and locked > now:
        return _SENT
    recent = session.exec(
        select(ShopStaffOtp)
        .where(ShopStaffOtp.staff_phone_id == row.id)
        .where(ShopStaffOtp.created_at >= now - timedelta(hours=1))
    ).all()
    if len(recent) >= OTP_MAX_PER_PHONE_PER_HOUR:
        return _SENT

    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(
        ShopStaffOtp(
            tenant_id=tenant.id,
            staff_phone_id=row.id,
            code_hash=_hash_code(row.id, code),
            expires_at=now + timedelta(minutes=OTP_TTL_MINUTES),
        )
    )
    session.commit()

    from ..sms import send_shop_staff_login_code

    send_shop_staff_login_code(session, tenant_id=tenant.id, to_phone=row.phone, shop_name=tenant.name, code=code)
    return _SENT


@public_router.post("/verify", response_model=TokenResponse)
@limiter.limit(_verify_limit)
def verify_code(
    request: Request,
    response: Response,
    body: VerifyCodeBody,
    session: Session = Depends(unscoped_session),
):
    """Exchange the texted code for a 30-day session."""
    wrong = HTTPException(status_code=401, detail="That code isn't right. Check the text and try again.")
    expired = HTTPException(status_code=401, detail="That code has expired. Ask for a new one.")
    found = _find_staff_phone(session, body.shop_number, body.mobile)
    if found is None:
        raise wrong
    tenant, row = found
    now = _now()
    locked = _aware(row.locked_until)
    if locked and locked > now:
        raise HTTPException(
            status_code=429, detail="Too many wrong codes. Wait a while, then ask for a new code."
        )

    otp = session.exec(
        select(ShopStaffOtp)
        .where(ShopStaffOtp.staff_phone_id == row.id)
        .where(ShopStaffOtp.consumed_at.is_(None))  # type: ignore[union-attr]
        .order_by(col(ShopStaffOtp.created_at).desc())
    ).first()
    if otp is None or _aware(otp.expires_at) < now or otp.attempts >= OTP_MAX_ATTEMPTS:
        raise expired

    otp.attempts += 1
    if not hmac.compare_digest(otp.code_hash, _hash_code(row.id, body.code.strip())):
        row.failed_attempts += 1
        if row.failed_attempts >= LOCKOUT_AFTER_FAILURES:
            row.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            row.failed_attempts = 0
        session.add(otp)
        session.add(row)
        session.commit()
        raise wrong

    otp.consumed_at = now
    session.add(otp)
    row.failed_attempts = 0
    row.locked_until = None
    row.last_login_at = now
    user = _ensure_staff_user(session, tenant, row)
    session.add(row)
    session.add(
        TenantEventLog(
            tenant_id=tenant.id,
            actor_user_id=user.id,
            actor_email=user.email,
            entity_type="session",
            event_type="login",
            event_summary=f"{row.full_name} signed in with a texted code",
        )
    )
    session.commit()
    invalidate_auth_cache()

    access, access_exp, refresh, refresh_exp = _issue_session_tokens(
        session,
        tenant_id=tenant.id,
        user_id=user.id,
        role=user.role,
        request=request,
        refresh_minutes=SESSION_DAYS * 24 * 60,
    )
    return deliver_tokens(
        request,
        response,
        TokenResponse(
            access_token=access,
            expires_in_seconds=access_exp,
            refresh_token=refresh,
            refresh_expires_in_seconds=refresh_exp,
        ),
    )


# ---------------------------------------------------------------------------
# Support office: manage a shop's staff mobiles
# ---------------------------------------------------------------------------

class StaffPhoneRead(BaseModel):
    id: UUID
    full_name: str
    mobile: str
    last_login_at: Optional[datetime] = None


class StaffPhoneCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=200)
    mobile: str = Field(..., min_length=6, max_length=40)


class StaffImportResponse(BaseModel):
    added: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)


def _read(row: ShopStaffPhone) -> StaffPhoneRead:
    return StaffPhoneRead(id=row.id, full_name=row.full_name, mobile=row.phone, last_login_at=row.last_login_at)


def _active_rows(session: Session, tenant_id: UUID) -> list[ShopStaffPhone]:
    return list(
        session.exec(
            select(ShopStaffPhone)
            .where(ShopStaffPhone.tenant_id == tenant_id)
            .where(ShopStaffPhone.is_active)
            .order_by(col(ShopStaffPhone.created_at).asc())
        )
    )


def _add_phone(
    session: Session, *, tenant: Tenant, full_name: str, mobile: str, actor: User | None
) -> ShopStaffPhone:
    """Register a mobile for a shop. Raises HTTPException with a plain message."""
    phone = normalize_phone(mobile)
    if not phone or len(phone) < 9:
        raise HTTPException(status_code=400, detail=f"'{mobile}' doesn't look like a mobile number")
    name = full_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="A name is required, so bookings show who made them")
    existing = session.exec(
        select(ShopStaffPhone).where(ShopStaffPhone.tenant_id == tenant.id).where(ShopStaffPhone.phone == phone)
    ).first()
    if existing is not None and existing.is_active:
        raise HTTPException(status_code=409, detail="That number is already registered for this shop")
    if len(_active_rows(session, tenant.id)) >= MAX_PHONES_PER_SHOP:
        raise HTTPException(
            status_code=409,
            detail=f"A shop can have up to {MAX_PHONES_PER_SHOP} mobile numbers. Remove one first.",
        )
    if existing is not None:
        existing.is_active = True
        existing.full_name = name
        existing.failed_attempts = 0
        existing.locked_until = None
        row = existing
    else:
        row = ShopStaffPhone(
            tenant_id=tenant.id, phone=phone, full_name=name, created_by_user_id=actor.id if actor else None
        )
    session.add(row)
    session.flush()
    _ensure_staff_user(session, tenant, row)
    return row


def _log_shop(session: Session, tenant: Tenant, summary: str, kind: str) -> None:
    """Adds and removals show in the shop's own activity log."""
    session.add(
        TenantEventLog(
            tenant_id=tenant.id,
            entity_type="shop_staff",
            event_type=kind,
            event_summary=summary,
        )
    )


def _site_for_hq(session: Session, auth: AuthContext, tenant_id: UUID) -> tuple[User, "object", Tenant]:
    current_user, parent = _parent_for_write(session, auth)
    tenant = session.get(Tenant, tenant_id)
    if tenant is None or not _tenant_linked_to_parent(session, parent.id, tenant.id):
        raise HTTPException(status_code=404, detail="Site is not linked to your account")
    return current_user, parent, tenant


def _record(session: Session, parent, tenant: Tenant, actor: User, kind: str, summary: str) -> None:
    session.add(
        ParentAccountEventLog(
            parent_account_id=parent.id,
            tenant_id=tenant.id,
            actor_user_id=actor.id,
            actor_email=actor.email,
            event_type=kind,
            event_summary=summary,
        )
    )


@hq_router.get("/sites/{tenant_id}/staff-phones", response_model=list[StaffPhoneRead])
def list_staff_phones(
    tenant_id: UUID,
    auth: AuthContext = Depends(require_owner),
    session: Session = Depends(unscoped_session),
):
    _user, _parent, tenant = _site_for_hq(session, auth, tenant_id)
    return [_read(r) for r in _active_rows(session, tenant.id)]


@hq_router.post("/sites/{tenant_id}/staff-phones", response_model=StaffPhoneRead, status_code=201)
def add_staff_phone(
    tenant_id: UUID,
    body: StaffPhoneCreate,
    auth: AuthContext = Depends(require_owner),
    session: Session = Depends(unscoped_session),
):
    user, parent, tenant = _site_for_hq(session, auth, tenant_id)
    row = _add_phone(session, tenant=tenant, full_name=body.full_name, mobile=body.mobile, actor=user)
    _record(session, parent, tenant, user, "shop_staff_phone_added", f"Added {row.full_name} to sign in to '{tenant.name}'")
    _log_shop(session, tenant, f"{row.full_name} ({row.phone}) added to shop sign-in by the Support office", "shop_staff_added")
    session.commit()
    return _read(row)


@hq_router.delete("/sites/{tenant_id}/staff-phones/{phone_id}", status_code=204)
def remove_staff_phone(
    tenant_id: UUID,
    phone_id: UUID,
    auth: AuthContext = Depends(require_owner),
    session: Session = Depends(unscoped_session),
):
    user, parent, tenant = _site_for_hq(session, auth, tenant_id)
    row = session.get(ShopStaffPhone, phone_id)
    if row is None or row.tenant_id != tenant.id or not row.is_active:
        raise HTTPException(status_code=404, detail="Number not found")
    row.is_active = False
    session.add(row)
    _cut_off_staff_user(session, row)
    _record(session, parent, tenant, user, "shop_staff_phone_removed", f"Removed {row.full_name} from signing in to '{tenant.name}'")
    _log_shop(session, tenant, f"{row.full_name} ({row.phone}) removed from shop sign-in by the Support office", "shop_staff_removed")
    session.commit()
    invalidate_auth_cache()
    return Response(status_code=204)


_HEADER_ALIASES = {
    "shop_number": {"shop_number", "shop number", "shop", "shop no", "shop #", "store number", "store"},
    "name": {"name", "full_name", "full name", "staff", "staff name", "person"},
    "mobile": {"mobile", "mobile number", "phone", "phone number", "mobile phone", "cell"},
}


def _column(headers: list[str], key: str) -> int | None:
    for i, h in enumerate(headers):
        if h.strip().lower() in _HEADER_ALIASES[key]:
            return i
    return None


@hq_router.post("/shop-staff-phones/import", response_model=StaffImportResponse)
async def import_staff_phones(
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_owner),
    session: Session = Depends(unscoped_session),
):
    """Bulk-load staff mobiles from a CSV with columns shop_number, name, mobile
    (one row per person). Rows that can't be added are reported, the rest are kept."""
    user, parent = _parent_for_write(session, auth)
    raw = await read_upload_capped(file, MAX_IMPORT_BYTES)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Save the file as CSV (UTF-8) and try again") from exc
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    headers = rows[0]
    c_shop, c_name, c_mobile = (_column(headers, k) for k in ("shop_number", "name", "mobile"))
    if c_shop is None or c_mobile is None or c_name is None:
        raise HTTPException(status_code=400, detail="The first row must have columns: shop_number, name, mobile")

    out = StaffImportResponse()
    linked: dict[str, Tenant | None] = {}
    for line_no, cells in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in cells):
            continue
        try:
            shop = normalize_shop_number(cells[c_shop])
            name, mobile = cells[c_name], cells[c_mobile]
        except IndexError:
            out.errors.append(f"Row {line_no}: missing columns")
            out.skipped += 1
            continue
        if not shop:
            out.errors.append(f"Row {line_no}: no shop number")
            out.skipped += 1
            continue
        if shop not in linked:
            linked[shop] = next(
                (t for t in _tenants_for_shop_number(session, shop) if _tenant_linked_to_parent(session, parent.id, t.id)),
                None,
            )
        tenant = linked[shop]
        if tenant is None:
            out.errors.append(f"Row {line_no}: shop {shop} isn't in your network")
            out.skipped += 1
            continue
        try:
            with session.begin_nested():
                _add_phone(session, tenant=tenant, full_name=name, mobile=mobile, actor=user)
            out.added += 1
        except HTTPException as exc:
            # Already registered is not a failure when re-running a list.
            out.errors.append(f"Row {line_no} (shop {shop}): {exc.detail}")
            out.skipped += 1
    session.add(
        ParentAccountEventLog(
            parent_account_id=parent.id,
            tenant_id=None,
            actor_user_id=user.id,
            actor_email=user.email,
            event_type="import_shop_staff_phones",
            event_summary=f"Imported shop staff mobiles: {out.added} added, {out.skipped} skipped",
        )
    )
    session.commit()
    out.errors = out.errors[:100]
    return out


# ---------------------------------------------------------------------------
# public: "my number isn't registered" -> registered staff approve by text
# ---------------------------------------------------------------------------

class JoinRequestBody(RequestCodeBody):
    full_name: str = Field(..., min_length=1, max_length=200)


class JoinRequestInfo(BaseModel):
    shop_name: str
    full_name: str
    mobile: str
    status: str


def _expire_if_due(session: Session, req: ShopStaffJoinRequest) -> ShopStaffJoinRequest:
    if req.status == "pending" and _aware(req.expires_at) < _now():
        req.status = "expired"
        session.add(req)
        session.commit()
    return req


@public_router.post("/join-request")
@limiter.limit(_request_limit)
def request_to_join(request: Request, body: JoinRequestBody, session: Session = Depends(unscoped_session)):
    """An unrecognised mobile asks to be added. Registered staff at that shop are
    texted a one-tap approve link; the Support office sees it too. Always answers
    the same, so it can't be used to probe shops or numbers."""
    phone = normalize_phone(body.mobile)
    name = body.full_name.strip()
    sent = {"requested": True}
    if not phone or len(phone) < 9 or not name:
        return sent
    now = _now()
    for tenant in _tenants_for_shop_number(session, body.shop_number):
        approvers = _active_rows(session, tenant.id)
        if not approvers:
            continue
        if any(a.phone == phone for a in approvers):
            return sent
        pending = session.exec(
            select(ShopStaffJoinRequest)
            .where(ShopStaffJoinRequest.tenant_id == tenant.id)
            .where(ShopStaffJoinRequest.status == "pending")
            .where(ShopStaffJoinRequest.expires_at >= now)
        ).all()
        if any(p.phone == phone for p in pending) or len(pending) >= JOIN_MAX_PENDING_PER_SHOP:
            return sent
        req = ShopStaffJoinRequest(
            tenant_id=tenant.id, phone=phone, full_name=name,
            expires_at=now + timedelta(hours=JOIN_REQUEST_HOURS),
        )
        session.add(req)
        session.flush()
        links: list[tuple[ShopStaffPhone, str]] = []
        for a in approvers:
            ap = ShopStaffJoinApprover(tenant_id=tenant.id, request_id=req.id, staff_phone_id=a.id)
            session.add(ap)
            links.append((a, ap.token))
        _log_shop(session, tenant, f"{name} ({phone}) asked to join shop sign-in", "shop_staff_join_requested")
        session.commit()

        from ..sms import send_shop_staff_join_request

        base = settings.public_base_url.rstrip("/")
        for a, token in links:
            send_shop_staff_join_request(
                session, tenant_id=tenant.id, to_phone=a.phone, shop_name=tenant.name,
                who=f"{name} ({phone})", link=f"{base}/shop-login/approve/{token}",
            )
        break
    return sent


def _approver_request(session: Session, token: str) -> tuple[ShopStaffJoinApprover, ShopStaffJoinRequest, Tenant]:
    ap = session.exec(select(ShopStaffJoinApprover).where(ShopStaffJoinApprover.token == token)).first()
    req = session.get(ShopStaffJoinRequest, ap.request_id) if ap else None
    tenant = session.get(Tenant, req.tenant_id) if req else None
    if ap is None or req is None or tenant is None:
        raise HTTPException(status_code=404, detail="This link isn't valid.")
    return ap, _expire_if_due(session, req), tenant


@public_router.get("/join/{token}", response_model=JoinRequestInfo)
@limiter.limit(public_read_limit)
def join_request_info(request: Request, token: str, session: Session = Depends(unscoped_session)):
    _ap, req, tenant = _approver_request(session, token)
    return JoinRequestInfo(shop_name=tenant.name, full_name=req.full_name, mobile=req.phone, status=req.status)


@public_router.post("/join/{token}/{decision}", response_model=JoinRequestInfo)
@limiter.limit(_verify_limit)
def decide_join_request(
    request: Request, token: str, decision: str, session: Session = Depends(unscoped_session)
):
    """A registered colleague taps approve or deny on the link texted to them."""
    if decision not in ("approve", "deny"):
        raise HTTPException(status_code=404, detail="Not found")
    ap, req, tenant = _approver_request(session, token)
    approver = session.get(ShopStaffPhone, ap.staff_phone_id)
    if req.status != "pending":
        raise HTTPException(status_code=410, detail=f"This request was already {req.status}.")
    if approver is None or not approver.is_active:
        raise HTTPException(status_code=403, detail="You're no longer registered at this shop.")
    if decision == "approve":
        _add_phone(session, tenant=tenant, full_name=req.full_name, mobile=req.phone, actor=None)
        req.status = "approved"
    else:
        req.status = "denied"
    req.decided_at = _now()
    req.decided_by = approver.full_name
    session.add(req)
    _log_shop(
        session, tenant,
        f"{approver.full_name} {req.status} {req.full_name} ({req.phone}) joining shop sign-in",
        "shop_staff_join_" + req.status,
    )
    session.commit()
    return JoinRequestInfo(shop_name=tenant.name, full_name=req.full_name, mobile=req.phone, status=req.status)


# Support office: see and decide a shop's requests (the fallback when no colleague answers)

class JoinRequestRead(BaseModel):
    id: UUID
    full_name: str
    mobile: str
    created_at: datetime


@hq_router.get("/sites/{tenant_id}/staff-join-requests", response_model=list[JoinRequestRead])
def list_join_requests(
    tenant_id: UUID,
    auth: AuthContext = Depends(require_owner),
    session: Session = Depends(unscoped_session),
):
    _user, _parent, tenant = _site_for_hq(session, auth, tenant_id)
    rows = session.exec(
        select(ShopStaffJoinRequest)
        .where(ShopStaffJoinRequest.tenant_id == tenant.id)
        .where(ShopStaffJoinRequest.status == "pending")
        .where(ShopStaffJoinRequest.expires_at >= _now())
        .order_by(col(ShopStaffJoinRequest.created_at).asc())
    ).all()
    return [JoinRequestRead(id=r.id, full_name=r.full_name, mobile=r.phone, created_at=r.created_at) for r in rows]


@hq_router.post("/sites/{tenant_id}/staff-join-requests/{request_id}/{decision}", status_code=204)
def decide_join_request_hq(
    tenant_id: UUID,
    request_id: UUID,
    decision: str,
    auth: AuthContext = Depends(require_owner),
    session: Session = Depends(unscoped_session),
):
    if decision not in ("approve", "deny"):
        raise HTTPException(status_code=404, detail="Not found")
    user, parent, tenant = _site_for_hq(session, auth, tenant_id)
    req = session.get(ShopStaffJoinRequest, request_id)
    if req is None or req.tenant_id != tenant.id:
        raise HTTPException(status_code=404, detail="Request not found")
    req = _expire_if_due(session, req)
    if req.status != "pending":
        raise HTTPException(status_code=410, detail=f"This request was already {req.status}.")
    if decision == "approve":
        _add_phone(session, tenant=tenant, full_name=req.full_name, mobile=req.phone, actor=user)
        req.status = "approved"
    else:
        req.status = "denied"
    req.decided_at = _now()
    req.decided_by = user.email
    session.add(req)
    _record(session, parent, tenant, user, f"shop_staff_join_{req.status}", f"{req.status.title()} {req.full_name} joining sign-in for '{tenant.name}'")
    _log_shop(session, tenant, f"Support office {req.status} {req.full_name} ({req.phone}) joining shop sign-in", "shop_staff_join_" + req.status)
    session.commit()
    return Response(status_code=204)
