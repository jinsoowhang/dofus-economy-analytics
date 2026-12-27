import re
import secrets
from dataclasses import dataclass
from datetime import UTC, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dofus_touch_economy.models import AutomationAudit, AutomationToken, UserAccount, utc_now
from dofus_touch_economy.ownership import OWNER_ID
from dofus_touch_economy.services.sales import lock_sales_write

API_PREFIX = "/api/automation/v1"
WORLD_KEY = "dofus-tal-kasha"
FORCE_PRICE_SCOPE = "write:prices:force"
SCOPES = (
    "read",
    "write:prices",
    "write:listings",
    "write:sales",
    "write:plans",
    "write:kamas",
    FORCE_PRICE_SCOPE,
)
RATE_LIMIT = 60
READ_RATE_LIMIT = 240
PREVIEW_TTL = timedelta(minutes=15)
_TOKEN = re.compile(r"Bearer tk_([0-9a-f]{32})\.([A-Za-z0-9_-]{43})", re.IGNORECASE)


class AutomationDenied(ValueError):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


def _digest(secret: str) -> str:
    return sha256(secret.encode("ascii")).hexdigest()


def available_scopes(owner_id: str) -> tuple[str, ...]:
    return (
        SCOPES
        if owner_id == OWNER_ID
        else tuple(scope for scope in SCOPES if scope != FORCE_PRICE_SCOPE)
    )


def create_token(session: Session, name: str, scopes: list[str], days: int) -> str:
    token_id = uuid4()
    secret = secrets.token_urlsafe(32)
    session.add(
        AutomationToken(
            id=token_id,
            name=name,
            secret_hash=_digest(secret),
            scopes=" ".join(
                scope for scope in available_scopes(session.owner_id) if scope in scopes
            ),
            expires_at=utc_now() + timedelta(days=days),
        )
    )
    session.commit()
    return f"tk_{token_id.hex}.{secret}"


def revoke_token(session: Session, token_id: UUID) -> bool:
    lock_sales_write(session)
    token = session.get(AutomationToken, token_id)
    if token is None:
        return False
    token.revoked_at = token.revoked_at or utc_now()
    session.commit()
    return True


def _require_active(row: AutomationToken | None) -> None:
    if row is None or row.revoked_at is not None or row.expires_at.replace(tzinfo=UTC) <= utc_now():
        raise AutomationDenied(401, "Invalid, expired, or revoked automation token.")


def authenticate(factory, registry, authorization: list[str]) -> tuple[UUID, str]:
    invalid = AutomationDenied(401, "Invalid, expired, or revoked automation token.")
    match = _TOKEN.fullmatch(authorization[0]) if len(authorization) == 1 else None
    if match is None:
        raise invalid
    token_id = UUID(hex=match[1])
    # Token identity must be resolved before opening the account-scoped session.
    # Read only the credential record and only by its exact public ID.
    with factory.kw["bind"].connect() as connection:
        row = connection.execute(
            select(AutomationToken.__table__).where(AutomationToken.id == token_id)
        ).one_or_none()
    if row is None or not secrets.compare_digest(row.secret_hash, _digest(match[2])):
        raise invalid
    _require_active(row)
    with registry() as session:
        owner = session.get(UserAccount, row.owner_id)
        if owner is None or owner.status != "approved":
            raise AutomationDenied(403, "Account approval required.")
    return token_id, row.owner_id


@dataclass
class AutomationCall:
    session: Session
    token_id: UUID
    audit_id: UUID
    endpoint: str

    def require_price_override(self) -> None:
        if self.session.owner_id != OWNER_ID:
            raise AutomationDenied(403, "Price overrides require the owner account.")
        token = self.session.get(AutomationToken, self.token_id)
        if FORCE_PRICE_SCOPE not in token.scopes.split():
            raise AutomationDenied(403, f"Token requires scope {FORCE_PRICE_SCOPE}.")

    @classmethod
    def start(cls, session: Session, token_id: UUID, endpoint: str, scope: str):
        lock_sales_write(session)
        token = session.get(AutomationToken, token_id)
        _require_active(token)
        now = utc_now()
        is_read = endpoint.startswith("GET ")
        read_endpoint = AutomationAudit.endpoint.startswith("GET ")
        count = session.scalar(
            select(func.count())
            .select_from(AutomationAudit)
            .where(
                AutomationAudit.token_id == token_id,
                read_endpoint if is_read else ~read_endpoint,
                AutomationAudit.occurred_at > now - timedelta(minutes=1),
            )
        )
        if count >= (READ_RATE_LIMIT if is_read else RATE_LIMIT):
            raise AutomationDenied(429, "Automation token rate limit exceeded.")
        event = AutomationAudit(token_id=token_id, endpoint=endpoint, occurred_at=now)
        session.add(event)
        token.last_used_at = now
        session.commit()
        if scope not in token.scopes.split():
            raise AutomationDenied(403, f"Token requires scope {scope}.")
        return cls(session, token_id, event.id, endpoint)

    def lock_write(self) -> None:
        lock_sales_write(self.session)
        _require_active(self.session.get(AutomationToken, self.token_id, populate_existing=True))

    def consume_preview(self, receipt_id: UUID | None) -> str:
        self.lock_write()
        preview = self.session.get(AutomationAudit, receipt_id) if receipt_id else None
        if (
            preview is None
            or preview.token_id != self.token_id
            or preview.endpoint != self.endpoint
            or preview.preview_hash is None
            or preview.consumed_at is not None
            or preview.occurred_at.replace(tzinfo=UTC) <= utc_now() - PREVIEW_TTL
        ):
            raise AutomationDenied(409, "A current dry-run preview is required.")
        preview.consumed_at = utc_now()
        return preview.preview_hash

    def finish(self, rows_changed: int = 0, *, preview_hash: str | None = None) -> UUID:
        event = self.session.get(AutomationAudit, self.audit_id)
        event.rows_changed = rows_changed
        event.preview_hash = preview_hash
        self.session.commit()
        return self.audit_id
