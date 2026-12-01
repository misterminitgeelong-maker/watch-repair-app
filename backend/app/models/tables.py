"""SQLModel table definitions (table=True)."""
from datetime import date, datetime, timezone
from typing import Any, Literal, Optional
import secrets
from uuid import UUID, uuid4
from pydantic import field_serializer
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, event, text
from sqlmodel import Field, SQLModel
from ..datetime_utils import as_utc_for_json

from .base import *  # noqa: F401,F403

class Tenant(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str
    slug: str = Field(index=True, unique=True)
    plan_tier: str = "starter"
    plan_code: str = "pro"
    default_currency: str = "AUD"
    timezone: str = "Australia/Melbourne"
    stripe_customer_id: Optional[str] = Field(default=None, index=True)
    stripe_subscription_id: Optional[str] = Field(default=None, index=True)
    # Stripe Connect (Express): customer invoice card payments settle to this connected account
    stripe_connect_account_id: Optional[str] = Field(default=None, index=True)
    stripe_connect_charges_enabled: bool = False
    stripe_connect_payouts_enabled: bool = False
    stripe_connect_details_submitted: bool = False
    # True when Stripe subscription is required after signup; cleared after first webhook confirms subscription.
    signup_payment_pending: bool = False
    # Mirrors Stripe subscription status: "trialing", "active", "past_due", "canceled", or None.
    subscription_status: Optional[str] = Field(default=None)
    # UTC timestamp when the Stripe trial ends (populated for trialing subscriptions).
    trial_end: Optional[datetime] = Field(default=None)
    # Platform-admin comp flag: when true, this tenant is permanently exempt from the
    # Stripe payment-required gate in get_auth_context, regardless of signup_payment_pending
    # or future subscription webhooks (e.g. a subscription.deleted event would otherwise
    # re-flag signup_payment_pending and lock the shop out again). Set via "Stop billing".
    billing_exempt: bool = False
    #: Mister Minit network tenant (HQ, retail shops, mobile operators). Set only
    #: by Minit provisioning — never inferred from the slug a user typed.
    is_minit: bool = Field(default=False, index=True)
    #: Platform-admin exception for a Minit-network shop (e.g. an early-tester franchisee
    #: on Pro): skip the forced Minit plan and the Minit-only plan restriction.
    keep_own_plan: bool = False
    is_active: bool = True
    auth_revoked_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # JSON array of tool keys from seed/mobile_services_tools.json (tenant van / kit inventory)
    toolkit_selected_keys: str = Field(default="[]")
    # When False, customer-facing SMS for mobile services (auto key) is skipped; tech reminders unchanged.
    mobile_services_customer_sms_enabled: bool = True
    # Ring-map dispatch: operator's base location for distance-based job routing
    base_lat: Optional[float] = None
    base_lng: Optional[float] = None
    ring_radius_km: int = Field(default=10)  # size of each priority ring in km
    # Xero OAuth (Mobile Services invoice sync)
    xero_tenant_id: Optional[str] = Field(default=None, index=True)
    xero_access_token: Optional[str] = None
    xero_refresh_token: Optional[str] = None
    xero_token_expires_at: Optional[datetime] = None
    xero_connection_status: Optional[str] = None  # disconnected, connected, error
    xero_default_sales_account_code: Optional[str] = None
    xero_default_tax_type: Optional[str] = None
    #: Physical store address for at-shop mobile bookings and provisioning.
    business_address: Optional[str] = Field(default=None, max_length=2000)
    #: SMS destination for new shop mobile booking alerts (operator dispatch).
    mobile_dispatch_phone: Optional[str] = Field(default=None, max_length=80)
    #: Classification alone must not enable new dispatch. Existing operators keep their state.
    mobile_dispatch_paused: bool = Field(default=False, sa_column_kwargs={"server_default": text("false")})
    #: Durable retirement marker; imports must never recreate/relink this operator.
    merged_into_tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id")
    #: Minit shop or mobile-operator number (e.g. 3269 Chadstone, 3904 operator).
    shop_number: Optional[str] = Field(default=None, max_length=10, index=True)
    #: TSS export Area column (e.g. VIC SOUTH, QLD WEST).
    minit_area: Optional[str] = Field(default=None, max_length=120)
    #: TSS export Region column (AU state, SW, NZ, SEA, …).
    minit_region: Optional[str] = Field(default=None, max_length=40, index=True)
    #: Australian Business Number shown on invoices (e.g. "12 345 678 901").
    abn: Optional[str] = Field(default=None, max_length=20)
    #: Shop contact phone printed on invoices (distinct from mobile_dispatch_phone).
    shop_phone: Optional[str] = Field(default=None, max_length=40)
    #: Shop contact email printed on invoices.
    shop_email: Optional[str] = Field(default=None, max_length=200)
    #: Bank / payment instructions printed on PDF invoices (e.g. BSB, account, PayID).
    payment_instructions: Optional[str] = Field(default=None, max_length=500)
    #: Hosted https URL of the shop logo shown in branded emails and PDFs.
    logo_url: Optional[str] = Field(default=None, max_length=1000)
    #: Hex brand colour used to tint email/PDF accents (e.g. "#1F6FEB").
    brand_color: Optional[str] = Field(default=None, max_length=9)
    #: JSON list of Mobile Services POS catalogue categories this shop sells
    #: (vehicle_key, general_service, garage_door). NULL = the default set.
    mobile_catalogue_categories_json: Optional[str] = None
    #: Weekly collected-cash target for the Mobile Services operations cockpit.
    mobile_weekly_target_cents: Optional[int] = None

class User(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_user_tenant_email"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    email: str = Field(index=True)
    full_name: str
    role: str = "owner"
    password_hash: str
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    #: This person's own mobile number (distinct from a tenant's shop_phone /
    #: mobile_dispatch_phone) — used e.g. to SMS a shop-owner invite link.
    mobile: Optional[str] = Field(default=None, max_length=40)
    #: JSON mobile commission rules (enabled, retainer_cents_per_period, rates_bp, eligible_job_statuses, …)
    mobile_commission_rules_json: Optional[str] = None

class ParentAccount(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str
    owner_email: str = Field(index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Website → Mobile Services auto-routing (multi-site): public UUID for POST URL, secret verifies caller
    mobile_lead_ingest_public_id: Optional[UUID] = Field(default=None, index=True, unique=True)
    mobile_lead_webhook_secret_hash: Optional[str] = None
    #: Separate secret for the SendGrid inbound-parse webhook (BCC'd enquiry
    #: emails). Sent as HTTP basic auth, never in the URL, and distinct from the
    #: website lead feed secret so one leaking doesn't expose the other.
    inbound_email_secret_hash: Optional[str] = None
    mobile_lead_default_tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id", ondelete="SET NULL")
    #: Final fallback when operators do not quote in time (typically HQ for manual quoting).
    mobile_lead_escalation_tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id", ondelete="SET NULL")
    #: Minutes each operator has to send a quote before the lead is offered to the next.
    mobile_lead_offer_timeout_minutes: int = Field(default=30)
    #: Max nearby operators to try before escalating to HQ.
    mobile_lead_max_operator_offers: int = Field(default=3)
    #: When true, all website leads skip operators and go straight to HQ (testing).
    mobile_lead_force_hq_dispatch: bool = Field(default=False)
    #: Opt-in: weekly "mobile services network" scorecard email (per-operator jobs/
    #: sales/enquiry-backlog for the most recently completed week) to owner_email.
    mobile_weekly_report_opt_in: bool = Field(default=False)
    last_mobile_weekly_report_sent_at: Optional[datetime] = None

class MobileLeadDispatch(SQLModel, table=True):
    """Website lead offered sequentially to operators; escalates to HQ when exhausted."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    #: offering | quoted | escalated_hq | failed
    status: str = Field(default="offering", index=True, max_length=32)
    suburb: str = Field(max_length=200)
    state_code: str = Field(max_length=8, index=True)
    suburb_normalized: str = Field(max_length=200, index=True)
    #: Original webhook payload (customer, vehicle, notes, …).
    payload_json: str
    #: Ordered JSON array of operator tenant UUID strings.
    candidate_operator_ids_json: str
    current_offer_index: int = Field(default=0)
    current_operator_tenant_id: Optional[UUID] = Field(default=None, index=True, foreign_key="tenant.id")
    offer_expires_at: Optional[datetime] = Field(default=None, index=True)
    auto_key_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="autokeyjob.id")
    offer_timeout_minutes: int = Field(default=30)
    max_operator_offers: int = Field(default=3)
    #: Set when the current operator taps Accept — stops timeout escalation even before a quote is sent.
    accepted_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class MobileSuburbRoute(SQLModel, table=True):
    """Maps customer suburb + state to a linked site (tenant) for automated mobile key web leads."""

    __table_args__ = (
        UniqueConstraint("parent_account_id", "state_code", "suburb_normalized", name="uq_mobile_suburb_route_parent_state_suburb"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    state_code: str = Field(index=True, max_length=8)
    suburb_normalized: str = Field(index=True, max_length=200)
    target_tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class InboundEmail(SQLModel, table=True):
    """Email captured from the inbound-parse webhook (e.g. Mister Minit enquiry-form BCC).

    Capture-and-triage v1: rows are stored raw and surfaced in the HQ inbox for
    manual job creation; a parser may later attach an auto_key_job_id.
    """

    __table_args__ = (
        UniqueConstraint("parent_account_id", "message_id", name="uq_inbound_email_parent_message_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    #: RFC 5322 Message-ID header incl. angle brackets; used to drop provider retries/duplicates.
    message_id: Optional[str] = Field(default=None, index=True, max_length=500)
    from_email: Optional[str] = Field(default=None, max_length=500)
    to_email: Optional[str] = Field(default=None, max_length=500)
    subject: Optional[str] = Field(default=None, max_length=1000)
    text_body: Optional[str] = None
    html_body: Optional[str] = None
    raw_headers: Optional[str] = None
    spf_result: Optional[str] = Field(default=None, max_length=200)
    dkim_result: Optional[str] = Field(default=None, max_length=500)
    sender_ip: Optional[str] = Field(default=None, max_length=60)
    #: new | processed | dismissed
    status: str = Field(default="new", index=True, max_length=20)
    auto_key_job_id: Optional[UUID] = Field(default=None, foreign_key="autokeyjob.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class IntakeJob(SQLModel, table=True):
    """Public website job submission waiting to be claimed by an operator via ring-map dispatch."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    # Submitted by the website customer
    customer_name: str = Field(max_length=300)
    customer_phone: Optional[str] = Field(default=None, max_length=80)
    customer_email: Optional[str] = Field(default=None, max_length=320)
    job_address: str = Field(max_length=2000)
    job_lat: float
    job_lng: float
    vehicle_make: Optional[str] = Field(default=None, max_length=120)
    vehicle_model: Optional[str] = Field(default=None, max_length=120)
    vehicle_year: Optional[str] = Field(default=None, max_length=10)
    registration_plate: Optional[str] = Field(default=None, max_length=32)
    description: Optional[str] = Field(default=None, max_length=4000)
    # Dispatch state
    status: str = Field(default="unclaimed", index=True)  # unclaimed | claimed | admin_review
    current_ring: int = Field(default=1)  # escalates: ring 1 → 2 → 3 as time passes
    ring_escalated_at: Optional[datetime] = None  # next escalation due after this
    claimed_by_tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id", index=True)
    claimed_at: Optional[datetime] = None
    # If claimed, the resulting AutoKeyJob id
    resulting_job_id: Optional[UUID] = Field(default=None, foreign_key="autokeyjob.id")
    #: Set once this job has been folded into a "jobs waiting nearby" digest alert — a job is
    #: alerted at most once, ever, regardless of how long it stays unclaimed after that.
    alerted_at: Optional[datetime] = Field(default=None, index=True)
    #: The HQ network this job belongs to. Pool listing/claim are scoped to it.
    parent_account_id: Optional[UUID] = Field(default=None, index=True, foreign_key="parentaccount.id")
    #: Public-submission dedupe key; see ProspectLead.external_ref.
    external_ref: Optional[str] = Field(default=None, max_length=200, sa_column_kwargs={"unique": True})
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

#: What a site *is* inside its network, independent of what it is billed for.
NETWORK_ROLE_HQ = "hq"
NETWORK_ROLE_RETAIL = "retail"
NETWORK_ROLE_OPERATOR = "operator"
NETWORK_ROLES: frozenset[str] = frozenset({NETWORK_ROLE_HQ, NETWORK_ROLE_RETAIL, NETWORK_ROLE_OPERATOR})

#: What a user may do across the network. Shop-level users have no row here —
#: their access is implied by their tenant being a site.
PARENT_ROLE_HQ_ADMIN = "hq_admin"
PARENT_ROLE_HQ_VIEWER = "hq_viewer"
PARENT_ROLES: frozenset[str] = frozenset({PARENT_ROLE_HQ_ADMIN, PARENT_ROLE_HQ_VIEWER})


class Region(SQLModel, table=True):
    """A named region inside one parent account's network (VIC, QLD WEST, …).

    ``code`` is the normalised key sites reference and imports resolve TSS
    region strings against; ``name`` is what HQ sees. Everything else is the
    stuff a franchise network wants to hang off a region and previously had
    nowhere to put: who runs it and who gets escalations.
    """

    __table_args__ = (
        UniqueConstraint("parent_account_id", "code", name="uq_region_parent_code"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    code: str = Field(max_length=40)
    name: str = Field(max_length=120)
    manager_name: Optional[str] = Field(default=None, max_length=200)
    manager_email: Optional[str] = Field(default=None, max_length=320)
    manager_phone: Optional[str] = Field(default=None, max_length=80)
    escalation_email: Optional[str] = Field(default=None, max_length=320)
    notes: Optional[str] = Field(default=None, max_length=2000)
    #: Monday email to manager_email: the region's week, its movers, and its exceptions.
    weekly_report_opt_in: bool = Field(default=False)
    last_weekly_report_sent_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ParentAccountSite(SQLModel, table=True):
    """The org chart: which tenants make up this network, and what each one is.

    A tenant may sit in more than one network on purpose — the directory import
    links a multi-site franchisee's shops to both the franchisee's own parent
    account and HQ's — so uniqueness is per (parent, tenant), not per tenant.
    """

    __table_args__ = (
        UniqueConstraint("parent_account_id", "tenant_id", name="uq_parentaccountsite_parent_tenant"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    network_role: str = Field(default=NETWORK_ROLE_RETAIL, max_length=16, index=True)
    # Reporting opt-in only; never changes operator/dispatch eligibility.
    mobile_reporting_enabled: bool = Field(default=False)
    region_id: Optional[UUID] = Field(default=None, index=True, foreign_key="region.id")
    # Messaging hub override: a state code, or NONE to leave the site out of every hub.
    messaging_state: Optional[str] = Field(default=None, max_length=8)
    # The franchise's mobile-service number (e.g. 2913) when it differs from the shop's own number.
    mv_number: Optional[str] = Field(default=None, max_length=16, index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SiteEntitlement(SQLModel, table=True):
    """What a site has access to and who pays for it.

    One site per franchisee shop; access is a set of entitlements on that site,
    each with a payer. ``payer`` is ``parent`` (the network, e.g. Minit pays) or
    ``tenant`` (the shop itself pays, e.g. a franchisee's own Pro). Billing
    counts active entitlements, never sites.
    """

    __table_args__ = (
        Index("ix_siteentitlement_site_kind", "site_id", "kind"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    site_id: UUID = Field(index=True, foreign_key="parentaccountsite.id", ondelete="CASCADE")
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    kind: str = Field(max_length=32)  # booking | mobile_services | pro | ...
    payer: str = Field(default="parent", max_length=16)  # parent | tenant
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    ended_at: Optional[datetime] = Field(default=None)
    source: str = Field(default="manual", max_length=40)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ParentMobileReportingSource(SQLModel, table=True):
    """Mobile reporting/dispatch consent without full shop account access."""

    __table_args__ = (
        UniqueConstraint("parent_account_id", "tenant_id", name="uq_parent_mobile_source"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    enabled: bool = Field(default=True)
    dispatch_enabled: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ParentAccountUser(SQLModel, table=True):
    """The access list: which users can act on this network, and how far.

    Kept separate from ParentAccountSite so "who is in the network" and "who
    can reach it" are two questions with two tables, each unique on its own
    natural key, instead of one table that had to be deduped on every read.
    """

    __table_args__ = (
        UniqueConstraint("parent_account_id", "user_id", name="uq_parentaccountuser_parent_user"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    user_id: UUID = Field(index=True, foreign_key="user.id")
    role: str = Field(default=PARENT_ROLE_HQ_VIEWER, max_length=16, index=True)
    #: When set, the grant is a regional manager's: they see this region's
    #: sites and cockpit and nothing else on the network.
    region_id: Optional[UUID] = Field(default=None, index=True, foreign_key="region.id")
    #: Saturday mobile KPI CSV goes to this HQ worker when True.
    email_mobile_kpi_report: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class HqOwnerInvite(SQLModel, table=True):
    """Platform-issued access to one HQ network, bound to a recipient email."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id", ondelete="CASCADE")
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    email: str
    full_name: str
    token_hash: str = Field(index=True, unique=True)
    status: str = Field(default="pending", index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    completed_at: Optional[datetime] = None

class ShopOwnerInvite(SQLModel, table=True):
    """One-time, expiring invite letting a shop owner set their own email/password.

    Provisioned shops start out sharing the HQ owner's credentials (see
    ``minit_provision.py``); an invite is locked to one specific existing owner
    ``User`` row at creation time so completion never has to re-guess "the
    owner" for a tenant that could in principle have more than one.
    """

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    owner_user_id: UUID = Field(index=True, foreign_key="user.id")
    token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    status: str = Field(default="pending", index=True)  # pending | completed | revoked | expired
    created_by_user_id: UUID = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    completed_at: Optional[datetime] = None
    #: Set when the reminder sweep re-sent the link shortly before expiry.
    reminder_sent_at: Optional[datetime] = None

class ShopStaffPhone(SQLModel, table=True):
    """A mobile number registered to a shop's booking account.

    Shop staff sign in by shop number + this mobile + a texted 6-digit code (see
    ``routes/shop_staff_login.py``). Each number is one person (up to three per
    shop) backed by its own ``User`` row, so bookings show who made them. The
    shop number alone never opens an account: the code goes to this phone.
    """

    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_shopstaffphone_tenant_phone"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    #: Normalised local form (``normalize_phone``), e.g. 0412345678.
    phone: str = Field(max_length=40, index=True)
    full_name: str = Field(max_length=200)
    user_id: Optional[UUID] = Field(default=None, foreign_key="user.id", ondelete="SET NULL")
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id", ondelete="SET NULL")
    last_login_at: Optional[datetime] = None
    #: Failed code attempts across codes since the last good sign-in (lockout).
    failed_attempts: int = 0
    locked_until: Optional[datetime] = None


class ShopStaffOtp(SQLModel, table=True):
    """A one-time sign-in code texted to a registered shop staff mobile."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    staff_phone_id: UUID = Field(index=True, foreign_key="shopstaffphone.id", ondelete="CASCADE")
    code_hash: str = Field(max_length=128)
    attempts: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    consumed_at: Optional[datetime] = None


class ShopStaffJoinRequest(SQLModel, table=True):
    """Someone at the till asked to add their mobile to the shop's sign-in.

    Registered staff are texted a one-tap approve link (one token each, so we
    know who approved); the Support office can also decide it. Nothing opens
    until a person approves.
    """

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    phone: str = Field(max_length=40, index=True)
    full_name: str = Field(max_length=200)
    status: str = Field(default="pending", index=True)  # pending | approved | denied | expired
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    decided_at: Optional[datetime] = None
    #: Who decided: a registered staff member's name, or the Support office user's email.
    decided_by: Optional[str] = Field(default=None, max_length=300)


class ShopStaffJoinApprover(SQLModel, table=True):
    """The one-tap link texted to one registered staff member for a join request."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    request_id: UUID = Field(index=True, foreign_key="shopstaffjoinrequest.id", ondelete="CASCADE")
    staff_phone_id: UUID = Field(foreign_key="shopstaffphone.id", ondelete="CASCADE")
    token: str = Field(default_factory=lambda: secrets.token_urlsafe(24), index=True, unique=True)


class ParentLinkRequest(SQLModel, table=True):
    """HQ asking to add an existing shop to its network, pending the shop's say-so.

    Linking used to take effect on HQ's word alone — a shop slug and its owner's
    email — and a linked shop can be entered with owner rights, so any network
    could annex any shop. The shop's owner now has to accept.
    """

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    #: The shop being asked. Named tenant_id so the shop's own session sees
    #: its requests through the normal tenant scope.
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    requested_by_user_id: UUID = Field(foreign_key="user.id")
    shop_number: Optional[str] = Field(default=None, max_length=32)
    status: str = Field(default="pending", index=True, max_length=16)  # pending | accepted | declined
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    decided_at: Optional[datetime] = None
    decided_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")


class ShopMobileBookingRequest(SQLModel, table=True):
    """Shop-initiated request for a mobile operator to accept before a job is created."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    requesting_tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    target_operator_tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    created_by_user_id: UUID = Field(index=True, foreign_key="user.id")
    status: str = Field(default="pending", index=True, max_length=32)
    customer_name: str = Field(max_length=300)
    phone: Optional[str] = Field(default=None, max_length=80)
    email: Optional[str] = Field(default=None, max_length=320)
    vehicle_make: Optional[str] = Field(default=None, max_length=120)
    vehicle_model: Optional[str] = Field(default=None, max_length=120)
    registration_plate: Optional[str] = Field(default=None, max_length=32)
    visit_location_type: str = Field(default="customer_site", max_length=32)
    job_address: str = Field(max_length=2000)
    job_suburb: Optional[str] = Field(default=None, max_length=200)
    job_state_code: Optional[str] = Field(default=None, max_length=8)
    operator_routing_rule: Optional[str] = Field(default=None, max_length=32)
    preferred_scheduled_at: Optional[datetime] = None
    job_type: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=4000)
    operator_response_at: Optional[datetime] = None
    operator_response_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    decline_reason: Optional[str] = Field(default=None, max_length=2000)
    resulting_auto_key_job_id: Optional[UUID] = Field(default=None, foreign_key="autokeyjob.id", unique=True)
    #: Deadline for the target operator to accept before this falls into the shared Dispatch Pool.
    offer_expires_at: Optional[datetime] = Field(default=None, index=True)
    #: Geocoded at creation (best-effort) so a pool fallback never needs to re-geocode.
    job_lat: Optional[float] = None
    job_lng: Optional[float] = None
    #: Set once this moved to the pool — the claimable IntakeJob any nearby operator can take.
    pool_intake_job_id: Optional[UUID] = Field(default=None, foreign_key="intakejob.id")
    #: How many operators this booking has been offered to (the first plus any re-offers).
    offer_count: int = Field(default=1)
    #: JSON list of operator tenant ids already offered, so a re-offer never repeats one.
    offered_operator_ids_json: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ParentAccountEventLog(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    tenant_id: Optional[UUID] = Field(default=None, index=True, foreign_key="tenant.id", ondelete="SET NULL")
    actor_user_id: Optional[UUID] = Field(default=None, index=True, foreign_key="user.id")
    actor_email: Optional[str] = None
    event_type: str = Field(index=True)
    event_summary: str
    #: Structured before/after manifest for administrative changes (no credentials).
    details_json: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class TenantEventLog(SQLModel, table=True):
    """Per-tenant audit log for notable business and security events."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    actor_user_id: Optional[UUID] = Field(default=None, index=True, foreign_key="user.id")
    actor_email: Optional[str] = None
    entity_type: str = Field(index=True)  # "session", "user", "invoice", "tenant"
    entity_id: Optional[UUID] = Field(default=None, index=True)
    event_type: str = Field(index=True)  # "login", "user_created", "invoice_created", "plan_changed"
    event_summary: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class NetworkConversation(SQLModel, table=True):
    """A direct thread between two sites (shop, operator or HQ) of one network.

    The pair is stored in a fixed order (lower id first) so there is only ever one
    thread per pair per network. HQ cannot read other sites' threads: only the two
    participants can.
    """

    __table_args__ = (
        UniqueConstraint("parent_account_id", "tenant_low_id", "tenant_high_id", name="uq_networkconversation_pair"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id", ondelete="CASCADE")
    tenant_low_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    tenant_high_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_message_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class NetworkMessage(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    conversation_id: UUID = Field(index=True, foreign_key="networkconversation.id", ondelete="CASCADE")
    sender_tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    sender_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id", ondelete="SET NULL")
    body: str = Field(max_length=2000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    #: When the other site opened the thread after this was sent.
    read_at: Optional[datetime] = None

class DeviceToken(SQLModel, table=True):
    """A phone-app push (FCM) registration token for one signed-in user."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    user_id: UUID = Field(index=True, foreign_key="user.id", ondelete="CASCADE")
    token: str = Field(max_length=512, unique=True, index=True)
    platform: str = Field(default="android", max_length=20)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CardPaymentIssue(SQLModel, table=True):
    """A customer's card was charged but the payment couldn't be applied.

    Created by the Stripe webhook when a checkout for a mobile invoice arrives
    for an invoice that is already paid/void or for a different amount. Shown in
    the shop's inbox until someone refunds it, applies it, or dismisses it.
    """
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    auto_key_invoice_id: Optional[UUID] = Field(default=None, index=True, foreign_key="autokeyinvoice.id")
    checkout_session_id: str = Field(max_length=255, unique=True)
    payment_intent_id: Optional[str] = Field(default=None, max_length=255)
    #: Connected account the charge was made on; None for legacy platform charges.
    stripe_account_id: Optional[str] = Field(default=None, max_length=255)
    amount_cents: int
    currency: str = "AUD"
    problem: str = Field(max_length=300)
    #: open | refunded | applied | dismissed
    status: str = Field(default="open", max_length=20, index=True)
    resolved_at: Optional[datetime] = None
    resolved_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StripeWebhookEvent(SQLModel, table=True):
    """Stripe event IDs already applied by the billing webhook.

    Stripe retries on any non-2xx and may deliver the same event more than once;
    the primary key on the event ID turns a redelivery into a no-op.
    """
    id: str = Field(primary_key=True, max_length=255)  # Stripe event id, e.g. "evt_..."
    event_type: str
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class MutationIdempotencyKey(SQLModel, table=True):
    """Client-generated keys that make a retried POST/PATCH/PUT a no-op.

    Offline queue items generate a key at enqueue time. If the server committed
    but the response was lost, replay hits the unique (tenant_id, key) row and
    returns the stored response instead of creating a duplicate.
    """
    __tablename__ = "mutationidempotencykey"
    __table_args__ = (
        UniqueConstraint("tenant_id", "key", name="uq_mutation_idempotency_tenant_key"),
    )
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    key: str = Field(max_length=128, index=True)
    method: str = Field(max_length=16)
    path: str = Field(max_length=512)
    request_hash: str = Field(max_length=64)
    # The row is inserted BEFORE the mutation runs, so the unique constraint is
    # what stops a concurrent replay executing twice. state tracks that window:
    # "in_progress" until the response is known, then "completed".
    state: str = Field(default="in_progress", max_length=16)
    status_code: int = Field(default=0)
    response_body: str = Field(default="")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
    completed_at: Optional[datetime] = Field(default=None)

class CustomService(SQLModel, table=True):
    """Tenant-defined service for watch or shoe repairs, shown alongside built-in catalogue."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    service_type: str = Field(index=True)  # "watch" | "shoe"
    name: str
    group_id: str = "custom"  # e.g. "custom" or an existing group id
    group_label: str = "Custom"
    price_cents: int
    pricing_type: str = "fixed"  # for shoe: fixed, from, quoted_upon_inspection, etc.
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Suburb(SQLModel, table=True):
    """Australian suburb/locality for prospect search. Populated from public data (e.g. matthewproctor/australianpostcodes)."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str = Field(index=True)
    state_code: str = Field(index=True)  # ACT, NSW, NT, QLD, SA, TAS, VIC, WA

class ProspectBusiness(SQLModel, table=True):
    """Stored business prospect from Google Places API collector. Deduped by place_id."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    place_id: str = Field(index=True, unique=True)
    name: str
    address: str = ""
    phone: Optional[str] = None
    website: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    category: str = Field(index=True)
    suburb_name: str = Field(index=True)
    state_code: str = Field(index=True)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ProspectLead(SQLModel, table=True):
    """Per-tenant CRM lead created from prospect search results."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True)
    place_id: Optional[str] = None
    name: str
    address: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    category: Optional[str] = None
    state_code: Optional[str] = None
    suburb_name: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    notes: Optional[str] = None
    status: str = Field(default="new")  # new | quote_needed | contacted | follow_up_due | won | lost
    #: prospected (found via Prospects search) | website_lead (routed from the website enquiry feed)
    source: str = Field(default="prospected", max_length=20, index=True)
    visit_scheduled_at: Optional[datetime] = None
    next_follow_up_on: Optional[date] = None
    customer_account_id: Optional[UUID] = Field(default=None, index=True)
    #: Public-submission dedupe key (``k:<parent>:<hash>`` for a client Idempotency-Key,
    #: ``f:<parent>:<fingerprint>:<bucket>`` for a payload fingerprint). Unique when set.
    external_ref: Optional[str] = Field(default=None, max_length=200, sa_column_kwargs={"unique": True})
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Customer(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    phone_normalized: Optional[str] = Field(default=None, index=True, max_length=20)
    address: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@event.listens_for(Customer, "before_insert")
@event.listens_for(Customer, "before_update")
def _populate_customer_phone_normalized(_mapper, _connection, target: Customer) -> None:
    from ..phone_utils import normalize_phone

    target.phone_normalized = normalize_phone(target.phone or "") if target.phone else None


class Watch(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_id: UUID = Field(foreign_key="customer.id")
    brand: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    movement_type: Optional[str] = None
    condition_notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class RepairJob(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "job_number", name="uq_repairjob_tenant_job_number"),
        CheckConstraint("deposit_cents >= 0", name="ck_repairjob_deposit_cents_non_negative"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    watch_id: UUID = Field(index=True, foreign_key="watch.id")
    assigned_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    customer_account_id: Optional[UUID] = Field(default=None, index=True, foreign_key="customeraccount.id")
    job_number: str = Field(index=True)
    status_token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    title: str
    description: Optional[str] = None
    priority: str = "normal"
    status: str = "awaiting_go_ahead"
    salesperson: Optional[str] = None
    collection_date: Optional[date] = None
    deposit_cents: int = 0
    pre_quote_cents: int = 0
    cost_cents: int = 0
    claimed_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    internal_notes: Optional[str] = None
    parts_eta: Optional[date] = None
    status_changed_at: Optional[datetime] = None
    #: Note shown to the customer on their status page ("waiting on parts from
    #: the Swiss supplier"). Set with a status change; the next status change
    #: replaces or clears it. Staff notes (change_note) are never shown.
    customer_note: Optional[str] = Field(default=None, max_length=280)
    customer_note_at: Optional[datetime] = None
    custom_fields_json: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class RepairJobNumberCounter(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, unique=True, foreign_key="tenant.id", ondelete="CASCADE")
    next_number: int = 1
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ShoeRepairJobNumberCounter(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, unique=True, foreign_key="tenant.id", ondelete="CASCADE")
    next_number: int = 1
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class JobStatusHistory(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    repair_job_id: UUID = Field(index=True, foreign_key="repairjob.id")
    old_status: Optional[str] = None
    new_status: str
    changed_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    change_note: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class RepairQueueDayState(SQLModel, table=True):
    """Per-user, per-tenant repair queue progress for one calendar day (tenant timezone)."""

    __tablename__ = "repairqueuedaystate"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "mode", "shop_date", name="uq_repair_queue_day_state_scope"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    user_id: UUID = Field(index=True, foreign_key="user.id")
    mode: str = Field(max_length=8)  # watch | shoe
    shop_date: str = Field(max_length=10)  # YYYY-MM-DD in tenant TZ
    done_ids_json: str = Field(default="[]")
    stats_json: str = Field(default="{}")
    queue_order_ids_json: str = Field(default="[]")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class WorkLog(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("minutes_spent >= 0", name="ck_worklog_minutes_spent_non_negative"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    repair_job_id: UUID = Field(index=True, foreign_key="repairjob.id")
    user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    note: Optional[str] = None
    minutes_spent: int = 0
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Attachment(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes >= 0",
            name="ck_attachment_file_size_bytes_non_negative",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    repair_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="repairjob.id")
    watch_id: Optional[UUID] = Field(default=None, index=True, foreign_key="watch.id")
    shoe_repair_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="shoerepairjob.id")
    auto_key_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="autokeyjob.id")
    uploaded_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    storage_key: str = Field(index=True, unique=True)
    file_name: Optional[str] = None
    content_type: Optional[str] = None
    file_size_bytes: Optional[int] = None
    label: Optional[str] = None  # e.g. "watch_front", "watch_back"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Quote(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    repair_job_id: UUID = Field(index=True, foreign_key="repairjob.id")
    status: str = "draft"
    subtotal_cents: int = 0
    tax_cents: int = 0
    #: Whether GST applies to this quote at all.
    gst_enabled: bool = True
    #: True = GST is already included within subtotal_cents (non-business default).
    #: False = GST is added on top of subtotal_cents (business default).
    gst_inclusive: bool = False
    total_cents: int = 0
    currency: str = "USD"
    approval_token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    approval_token_expires_at: Optional[datetime] = Field(default=None, index=True)
    sent_at: Optional[datetime] = None
    #: When the no-decision reminder SMS went out (one reminder per quote).
    reminder_sent_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class QuoteLineItem(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    quote_id: UUID = Field(index=True, foreign_key="quote.id")
    item_type: str
    description: str
    quantity: float = 1
    unit_price_cents: int
    total_price_cents: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Approval(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    quote_id: UUID = Field(index=True, foreign_key="quote.id")
    decision: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    customer_signature_data_url: Optional[str] = None  # Base64 PNG data URL from signature pad
    decided_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Invoice(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_invoice_tenant_invoice_number"),
        # One invoice per quote; a double submit used to create two.
        Index("uq_invoice_quote", "quote_id", unique=True),
        CheckConstraint("subtotal_cents >= 0", name="ck_invoice_subtotal_cents_non_negative"),
        CheckConstraint("tax_cents >= 0", name="ck_invoice_tax_cents_non_negative"),
        CheckConstraint("total_cents >= 0", name="ck_invoice_total_cents_non_negative"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    repair_job_id: UUID = Field(index=True, foreign_key="repairjob.id")
    quote_id: Optional[UUID] = Field(default=None, foreign_key="quote.id")
    invoice_number: str = Field(index=True)
    status: str = "unpaid"
    subtotal_cents: int = 0
    tax_cents: int = 0
    gst_enabled: bool = True
    gst_inclusive: bool = False
    total_cents: int = 0
    currency: str = "USD"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    xero_invoice_id: Optional[str] = Field(default=None, index=True)
    xero_sync_status: Optional[str] = None  # pending, synced, failed, skipped
    xero_sync_error: Optional[str] = None
    xero_synced_at: Optional[datetime] = None
    #: Xero-hosted "view & pay online" URL, populated after sync when available.
    xero_online_invoice_url: Optional[str] = None

class InvoiceNumberCounter(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, unique=True, foreign_key="tenant.id", ondelete="CASCADE")
    next_number: int = 1
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Payment(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_payment_amount_cents_non_negative"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    invoice_id: UUID = Field(index=True, foreign_key="invoice.id")
    amount_cents: int
    currency: str = "USD"
    status: str = "succeeded"
    provider: str = "manual"
    provider_reference: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SmsLog(SQLModel, table=True):
    """Audit trail for every SMS sent (or attempted) by the system."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    # No foreign key to the job tables, deliberately. This row is written in its own
    # transaction before the provider call (see sms._begin_sms_log) so the attempt is
    # recorded even if the caller later rolls back — which means it can legitimately
    # reference a job that is not committed yet, and must outlive one that is deleted
    # (routes/repair_jobs.py deletes jobs). tenant_id keeps its FK: a tenant always
    # exists before any message is sent.
    repair_job_id: Optional[UUID] = Field(default=None, index=True)
    shoe_repair_job_id: Optional[UUID] = Field(default=None, index=True)
    auto_key_job_id: Optional[UUID] = Field(default=None, index=True)
    to_phone: str
    body: str
    event: str  # e.g. "quote_sent", "job_live", "status_ready"
    provider_sid: Optional[str] = None  # Twilio message SID
    status: str = "dry_run"  # "sent" | "dry_run" | "failed" | "suppressed"
    attempt_count: int = 0
    last_attempt_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SmsSuppression(SQLModel, table=True):
    """A phone number that texted STOP (or equivalent) to the shared sending number.

    Deliberately NOT tenant-scoped: the opt-out is addressed to the number, which
    every operator shares, and carriers/Twilio block all further traffic from it
    regardless of which shop sent it. One row per normalised phone; `active` flips
    back to False on START/UNSTOP so the history of the opt-out is kept.
    `source_tenant_id` (not named tenant_id, so the tenant scope does not hide the
    row from other shops' sends) is only the shop the reply was attributed to.
    """
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    phone_normalized: str = Field(unique=True, index=True, max_length=32)
    active: bool = Field(default=True, index=True)
    keyword: Optional[str] = Field(default=None, max_length=32)
    source_tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id", ondelete="SET NULL")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class InboundSmsReceipt(SQLModel, table=True):
    """One row per Twilio MessageSid already processed by the inbound webhook, so a
    replayed (validly signed) POST is a no-op. Written in the same transaction as
    the message it guards."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    message_sid: str = Field(unique=True, index=True, max_length=64)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EmailLog(SQLModel, table=True):
    """Audit trail for every email sent or attempted — customer-facing and operator alerts.

    Rows are written before the provider call so a later commit failure leaves a
    spurious log rather than a silent send. `payload_json` holds enough of the
    message (subject, bodies, shop name, reply-to) for the redelivery sweep;
    attachments are not stored.
    """
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    to_email: str
    event: str  # e.g. "quote_sent", "shop_mobile_booking_pending"
    status: str = "dry_run"  # "sent" | "dry_run" | "failed"
    error: Optional[str] = Field(default=None, max_length=500)
    attempt_count: int = 0
    last_attempt_at: Optional[datetime] = None
    payload_json: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)

class JobMessage(SQLModel, table=True):
    """Manual two-way SMS messages between shop and customer, linked to a job."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    repair_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="repairjob.id")
    shoe_repair_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="shoerepairjob.id")
    auto_key_job_id: Optional[UUID] = Field(default=None, index=True, foreign_key="autokeyjob.id")
    direction: str  # "outbound" | "inbound"
    body: str
    from_phone: Optional[str] = None
    to_phone: Optional[str] = None
    twilio_sid: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ImportLog(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    uploaded_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    file_name: str
    file_type: str
    total_rows: int = 0
    imported_count: int = 0
    skipped_count: int = 0
    customers_created_count: int = 0
    status: str = "processing"  # "processing" | "completed" | "failed"
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ImportLogDetail(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    import_log_id: UUID = Field(index=True, foreign_key="importlog.id")
    row_number: int
    skip_reason: Optional[str] = None
    created_repair_job_id: Optional[UUID] = Field(default=None, foreign_key="repairjob.id")
    created_customer_id: Optional[UUID] = Field(default=None, foreign_key="customer.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CustomerOrder(SQLModel, table=True):
    """Shop-sourced items ordered on a customer's behalf (bands, remotes, parts, etc.)."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_id: Optional[UUID] = Field(default=None, index=True, foreign_key="customer.id")
    title: str
    description: Optional[str] = None
    supplier: Optional[str] = None
    status: str = Field(default="to_order")  # to_order | ordered | arrived | notified | collected
    priority: str = Field(default="normal")  # normal | high | urgent
    estimated_cost_cents: int = 0
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Shoe(SQLModel, table=True):
    """A pair (or single) of shoes linked to a customer — parallel to Watch."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_id: UUID = Field(index=True, foreign_key="customer.id")
    shoe_type: Optional[str] = None   # e.g. "boots", "sneakers", "dress", "sandals"
    brand: Optional[str] = None
    color: Optional[str] = None
    description_notes: Optional[str] = None
    #: Manufacturer model and size (e.g. "Arizona", "41"); used for stock and warranty.
    model_name: Optional[str] = None
    size: Optional[str] = None
    #: Proof of purchase: when and where it was bought and the receipt/order reference.
    purchase_date: Optional[date] = None
    purchase_store: Optional[str] = None
    purchase_ref: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ShoeRepairJob(SQLModel, table=True):
    """A shoe repair job — parallel to RepairJob."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shoe_id: UUID = Field(index=True, foreign_key="shoe.id")
    assigned_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    customer_account_id: Optional[UUID] = Field(default=None, index=True, foreign_key="customeraccount.id")
    job_number: str = Field(index=True)
    status_token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    title: str
    description: Optional[str] = None
    priority: str = "normal"
    status: str = "awaiting_go_ahead"
    #: Customer-facing note for the status page (see RepairJob.customer_note).
    customer_note: Optional[str] = Field(default=None, max_length=280)
    customer_note_at: Optional[datetime] = None
    salesperson: Optional[str] = None
    collection_date: Optional[date] = None
    deposit_cents: int = 0
    cost_cents: int = 0
    # Quote approval
    quote_approval_token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    quote_approval_token_expires_at: Optional[datetime] = Field(default=None, index=True)
    quote_status: str = "none"  # "none" | "sent" | "approved" | "declined"
    claimed_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    custom_fields_json: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ShoeRepairJobShoe(SQLModel, table=True):
    """Additional shoe pairs linked to a ShoeRepairJob beyond the primary shoe_id."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shoe_repair_job_id: UUID = Field(index=True, foreign_key="shoerepairjob.id")
    shoe_id: UUID = Field(foreign_key="shoe.id")
    sort_order: int = Field(default=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ShoeRepairJobItem(SQLModel, table=True):
    """A catalogue line item selected for a shoe repair job."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shoe_repair_job_id: UUID = Field(index=True, foreign_key="shoerepairjob.id")
    catalogue_key: str          # e.g. "heels__all_pegged_pin_heels"
    catalogue_group: str        # e.g. "heels"
    item_name: str
    pricing_type: str           # e.g. "fixed", "from", "pair", …
    unit_price_cents: Optional[int] = None  # null for quoted_upon_inspection
    quantity: float = 1.0
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ShoeJobStatusHistory(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shoe_repair_job_id: UUID = Field(index=True, foreign_key="shoerepairjob.id")
    old_status: Optional[str] = None
    new_status: str
    changed_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    change_note: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AutoKeyJob(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "job_number", name="uq_autokeyjob_tenant_job_number"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_id: UUID = Field(index=True, foreign_key="customer.id")
    assigned_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    customer_account_id: Optional[UUID] = Field(default=None, index=True, foreign_key="customeraccount.id")
    job_number: str = Field(index=True)
    status_token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    title: str
    description: Optional[str] = None
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    vehicle_year: Optional[int] = None
    registration_plate: Optional[str] = None
    vin: Optional[str] = None
    key_type: Optional[str] = None
    blade_code: Optional[str] = None
    chip_type: Optional[str] = None
    tech_notes: Optional[str] = None
    key_quantity: int = 1
    programming_status: str = "not_required"
    priority: str = "normal"
    status: str = "awaiting_quote"
    # ServiceM8-style scheduling and location
    scheduled_at: Optional[datetime] = None
    job_address: Optional[str] = None  # For mobile jobs; falls back to customer address
    job_type: Optional[str] = None  # e.g. Key Cutting (in-store), Lockout – Car, etc.
    visit_order: Optional[int] = None  # Route order for same-day jobs (lower = first)
    booking_confirmation_token: Optional[str] = Field(default=None, index=True, unique=True)
    customer_intake_token: Optional[str] = Field(default=None, index=True, unique=True)
    additional_services_json: Optional[str] = None  # JSON array of {preset?, custom?}
    salesperson: Optional[str] = None
    collection_date: Optional[date] = None
    deposit_cents: int = 0
    cost_cents: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    #: Set the first time the job transitions to work_completed. Used for KPI cycle-time,
    #: schedule adherence, and same-day invoice metrics.
    work_completed_at: Optional[datetime] = None
    #: Revenue share tier key — must match keys in technician rates_bp (shop_referred, tech_sourced, minit_sourced).
    commission_lead_source: str = Field(default="shop_referred", max_length=64)
    referring_shop_tenant_id: Optional[UUID] = Field(default=None, index=True, foreign_key="tenant.id", ondelete="SET NULL")
    shop_mobile_booking_request_id: Optional[UUID] = Field(
        default=None, foreign_key="shopmobilebookingrequest.id", unique=True
    )
    pricing_ref_id: Optional[UUID] = Field(default=None, index=True)
    pricing_type: Optional[str] = Field(default=None, max_length=32)  # oem_key | service | garage
    quoted_price: Optional[float] = Field(default=None)  # AUD dollars from pricing catalogue
    callout_inclusive: Optional[bool] = Field(default=None)
    custom_fields_json: Optional[str] = None


@event.listens_for(AutoKeyJob, "before_insert")
@event.listens_for(AutoKeyJob, "before_update")
def _stamp_auto_key_work_completed_at(_mapper, _connection, target: AutoKeyJob) -> None:
    """KPI "jobs completed" counts work_completed_at, so stamp it on any route into a done status.

    Covers aliases (completed, collected), jumping straight to invoice_paid, bulk status
    changes and payment webhooks, none of which go through the single-job status endpoint.
    """
    from ..auto_key_status import canonical_auto_key_status

    if target.work_completed_at is None and canonical_auto_key_status(target.status or "") in {
        "work_completed",
        "invoice_paid",
    }:
        target.work_completed_at = datetime.now(timezone.utc)


class OemKeyPricing(SQLModel, table=True):
    """Global OEM key price catalogue (Supabase-managed)."""
    __tablename__ = "oem_key_pricing"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    make: str = Field(index=True)
    model_variant: Optional[str] = None
    job_type: str  # Add Key | AKL
    chip_type: Optional[str] = None
    key_type: Optional[str] = None
    service_location: Optional[str] = None
    tool_required: Optional[str] = None
    retail_price: Optional[float] = None  # null = POA
    callout_inclusive: bool = False
    notes: Optional[str] = None
    active: bool = True

class ServicePricing(SQLModel, table=True):
    """General mobile service price catalogue (Supabase-managed)."""
    __tablename__ = "service_pricing"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    category: str = Field(index=True)
    service_name: str
    unit: Optional[str] = None
    retail_price: Optional[float] = None  # null = POA
    callout_inclusive: bool = False
    notes: Optional[str] = None
    active: bool = True

class GarageServicingPricing(SQLModel, table=True):
    """Garage door servicing price catalogue (Supabase-managed)."""
    __tablename__ = "garage_servicing_pricing"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    service_name: str = Field(index=True)
    description: Optional[str] = None
    part_cost_notes: Optional[str] = None
    labour_time: Optional[str] = None
    retail_price: float
    callout_inclusive: bool = False
    notes: Optional[str] = None
    active: bool = True

class AutoKeyQuote(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    auto_key_job_id: UUID = Field(index=True, foreign_key="autokeyjob.id")
    status: str = "draft"
    subtotal_cents: int = 0
    tax_cents: int = 0
    gst_enabled: bool = True
    gst_inclusive: bool = False
    total_cents: int = 0
    currency: str = "AUD"
    sent_at: Optional[datetime] = None
    #: When the no-decision reminder SMS went out (one reminder per quote).
    reminder_sent_at: Optional[datetime] = None
    quote_approval_token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    signature_storage_key: Optional[str] = None
    signed_at: Optional[datetime] = None
    signer_name: Optional[str] = None
    #: Two-outcome quotes: labels for options "A"/"B" (None on ordinary quotes). Until the tech picks
    #: ``selected_option`` the quote totals hold the higher option, so reports see the most it can be.
    option_a_label: Optional[str] = None
    option_b_label: Optional[str] = None
    selected_option: Optional[str] = None
    selected_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AutoKeyQuoteLineItem(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    auto_key_quote_id: UUID = Field(index=True, foreign_key="autokeyquote.id")
    #: "A" / "B" on two-outcome quotes; None = shared by every outcome.
    option_key: Optional[str] = None
    description: str
    quantity: float = 1
    unit_price_cents: int
    total_price_cents: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AutoKeyInvoice(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_autokeyinvoice_tenant_invoice_number"),
        # At most one invoice per quote (NULLs stay distinct, so cost-based invoices are unaffected).
        # Makes the manual "from quote", portal-approval, and completion auto-create paths race-safe.
        UniqueConstraint("auto_key_quote_id", name="uq_autokeyinvoice_quote"),
        CheckConstraint("subtotal_cents >= 0", name="ck_autokeyinvoice_subtotal_cents_non_negative"),
        CheckConstraint("tax_cents >= 0", name="ck_autokeyinvoice_tax_cents_non_negative"),
        CheckConstraint("total_cents >= 0", name="ck_autokeyinvoice_total_cents_non_negative"),
        # At most one cost-based (quoteless) invoice per job — closes the no-quote completion race
        # while still allowing a multi-quote job to carry one invoice per quote.
        Index(
            "uq_autokeyinvoice_costbased_per_job",
            "auto_key_job_id",
            unique=True,
            sqlite_where=text("auto_key_quote_id IS NULL"),
            postgresql_where=text("auto_key_quote_id IS NULL"),
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    auto_key_job_id: UUID = Field(index=True, foreign_key="autokeyjob.id")
    auto_key_quote_id: Optional[UUID] = Field(default=None, foreign_key="autokeyquote.id")
    invoice_number: str = Field(index=True)
    status: str = "unpaid"
    subtotal_cents: int = 0
    tax_cents: int = 0
    gst_enabled: bool = True
    gst_inclusive: bool = False
    total_cents: int = 0
    currency: str = "AUD"
    payment_method: Optional[str] = None  # cash, eftpos, bank
    paid_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    #: Opaque token for customer-facing invoice page (SMS); not exposed on authenticated reads.
    customer_view_token: Optional[str] = Field(default=None, index=True, unique=True)
    xero_invoice_id: Optional[str] = Field(default=None, index=True)
    xero_sync_status: Optional[str] = None  # pending, synced, failed, skipped
    xero_sync_error: Optional[str] = None
    xero_synced_at: Optional[datetime] = None

class CustomerAccount(SQLModel, table=True):
    subscription_plan: str = "none"  # "starter", "pro", "fleet", "none"
    subscription_active: bool = False
    subscription_start_date: Optional[date] = None
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    name: str
    account_code: Optional[str] = Field(default=None, index=True)
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address: Optional[str] = None
    payment_terms_days: int = 30
    notes: Optional[str] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Fleet/Dealer fields
    account_type: Optional[str] = Field(default=None, index=True)
    fleet_size: Optional[int] = None
    primary_contact_name: Optional[str] = None
    primary_contact_phone: Optional[str] = None
    billing_cycle: Optional[str] = Field(default=None, index=True)
    credit_limit: Optional[int] = None
    account_notes: Optional[str] = None

class CustomerAccountMembership(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_account_id: UUID = Field(index=True, foreign_key="customeraccount.id")
    customer_id: UUID = Field(index=True, foreign_key="customer.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CustomerAccountInvoice(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("subtotal_cents >= 0", name="ck_customeraccountinvoice_subtotal_cents_non_negative"),
        CheckConstraint("tax_cents >= 0", name="ck_customeraccountinvoice_tax_cents_non_negative"),
        CheckConstraint("total_cents >= 0", name="ck_customeraccountinvoice_total_cents_non_negative"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_account_id: UUID = Field(index=True, foreign_key="customeraccount.id")
    invoice_number: str = Field(index=True)
    period_year: int
    period_month: int
    status: str = "unpaid"
    subtotal_cents: int = 0
    tax_cents: int = 0
    total_cents: int = 0
    currency: str = "AUD"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Xero sync (one aggregated invoice per B2B statement; a line per job).
    xero_invoice_id: Optional[str] = Field(default=None, index=True)
    xero_sync_status: Optional[str] = None  # pending | synced | failed | skipped
    xero_sync_error: Optional[str] = None
    xero_synced_at: Optional[datetime] = None

class CustomerAccountInvoiceLine(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_customeraccountinvoiceline_amount_cents_non_negative"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_account_invoice_id: UUID = Field(index=True, foreign_key="customeraccountinvoice.id")
    source_type: str
    source_job_id: UUID = Field(index=True)
    job_number: str
    description: str
    amount_cents: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StockItem(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    item_code: str = Field(index=True)
    group_code: str = Field(default="", index=True)
    group_name: Optional[str] = None
    item_description: Optional[str] = None
    description2: Optional[str] = None
    description3: Optional[str] = None
    full_description: Optional[str] = None
    unit_description: Optional[str] = None
    pack_description: Optional[str] = None
    pack_qty: float = 0
    cost_price_cents: int = 0
    retail_price_cents: int = 0
    system_stock_qty: float = 0
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StocktakeSession(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    name: str
    status: str = Field(default="draft", index=True)
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    completed_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    group_code_filter: Optional[str] = None
    group_name_filter: Optional[str] = None
    search_filter: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None

class StocktakeLine(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    stocktake_session_id: UUID = Field(index=True, foreign_key="stocktakesession.id")
    stock_item_id: UUID = Field(index=True, foreign_key="stockitem.id")
    expected_qty: float = 0
    counted_qty: Optional[float] = None
    variance_qty: Optional[float] = None
    variance_value_cents: Optional[int] = None
    counted_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    counted_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StockAdjustment(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    stock_item_id: UUID = Field(index=True, foreign_key="stockitem.id")
    stocktake_session_id: UUID = Field(index=True, foreign_key="stocktakesession.id")
    old_qty: float = 0
    new_qty: float = 0
    variance_qty: float = 0
    variance_value_cents: int = 0
    reason: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class PortalSession(SQLModel, table=True):
    """Short-lived session token for the customer self-service portal."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    email: str = Field(index=True)
    #: Set when the session was opened by phone + ticket number rather than by
    #: an emailed link: it is then limited to this customer's jobs at one shop.
    customer_id: Optional[UUID] = Field(default=None, index=True)
    tenant_id: Optional[UUID] = Field(default=None, index=True)
    token: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    expires_at: datetime
    status_notify_email: bool = False
    status_notify_sms: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PortalAccessCode(SQLModel, table=True):
    """One-time code texted to the phone on a repair before a scoped portal session opens.

    Created only after the phone number and ticket number matched a job, so
    guessing a ticket number is not enough to see anyone's repairs.
    """

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    customer_id: UUID = Field(index=True)
    tenant_id: UUID = Field(index=True)
    code_hash: str = Field(max_length=128)
    attempts: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    consumed_at: Optional[datetime] = None


class UserNotificationPreference(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    user_id: UUID = Field(index=True, foreign_key="user.id")
    email_quote_approved: bool = True
    email_invoice_paid: bool = True
    email_sms_reply: bool = True
    email_daily_digest: bool = False
    #: Scheduled sales-by-category report emails (see services/sales_report_email.py).
    #: last_*_sent_at tracks the period already sent so the scheduler stays idempotent.
    email_weekly_sales_report: bool = False
    email_monthly_sales_report: bool = False
    email_weekly_regional_report: bool = False
    last_weekly_sales_report_sent_at: Optional[datetime] = None
    last_monthly_sales_report_sent_at: Optional[datetime] = None
    last_weekly_regional_report_sent_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TenantApiKey(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    name: str = Field(max_length=120)
    key_prefix: str = Field(max_length=16)
    key_hash: str = Field(max_length=128)
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TenantWebhookSubscription(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    url: str = Field(max_length=512)
    event_types: str = Field(max_length=512)  # comma-separated
    secret: str = Field(max_length=64)
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RefreshSession(SQLModel, table=True):
    """A persisted refresh-token session (one per device/login).

    The primary key ``id`` is the session id (``sid``) carried by both the
    access token and its refresh token; ``jti`` is the refresh token id. Storing
    these enables true per-device revocation (``/auth/sessions/revoke-others``):
    revoking a row prevents that refresh token from minting new access tokens.
    Schema is created by migration 20260531_refresh_session.
    """
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True)
    user_id: UUID = Field(index=True)
    jti: str = Field(max_length=64, index=True, unique=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_used_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    revoked_at: Optional[datetime] = Field(default=None, index=True)
    user_agent: Optional[str] = Field(default=None, max_length=400)
    #: Refresh tokens rotate on every use: ``jti`` is the one live token and
    #: ``previous_jti`` the one it replaced. Presenting ``previous_jti`` again
    #: after the grace window means two parties hold the token (one stole it),
    #: so the whole session is revoked (reuse detection).
    previous_jti: Optional[str] = Field(default=None, max_length=64, index=True)
    rotated_at: Optional[datetime] = None
    revoked_reason: Optional[str] = Field(default=None, max_length=40)

class CustomerPortalSession(SQLModel, table=True):
    """Slug+phone session token for the mobile-key customer self-service portal.

    Distinct from PortalSession (email-based watch/shoe lookup); this backs the
    per-shop mobile key booking portal in routes/customer_portal_public.py.
    Schema is created by migration 20260426_customer_portal_session.
    """
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True)
    customer_id: UUID = Field(index=True)
    token: str = Field(max_length=64, index=True, unique=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime

class CustomerPortalOtp(SQLModel, table=True):
    """A one-time code texted to a phone before the mobile-key portal opens.

    The portal used to hand a 30-day session to whoever typed a phone number,
    which exposed that customer's name, email, addresses and loyalty balance.
    """

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    phone: str = Field(max_length=80, index=True)
    name: str = Field(max_length=300)
    code_hash: str = Field(max_length=128)
    attempts: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    consumed_at: Optional[datetime] = None


class LoyaltyTier(SQLModel, table=True):
    id: int = Field(primary_key=True)  # 1=Bronze 2=Silver 3=Gold 4=Platinum
    name: str = Field(index=True, unique=True)
    label: str  # Fixer / Regular / Trusted / Master
    min_spend_cents: int  # rolling 12-month AUD threshold
    earn_multiplier_x100: int  # 100=1.0× 125=1.25× 150=1.5× 200=2.0×
    points_expiry_months: Optional[int] = None  # None = never expires

class CustomerLoyalty(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "customer_id", name="uq_customerloyalty_tenant_customer"),
    )
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_id: UUID = Field(index=True, foreign_key="customer.id")
    tier_id: int = Field(default=1, foreign_key="loyaltytier.id")
    points_balance: int = 0
    joined_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class PointsLedger(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_pointsledger_idempotency"),
    )
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    customer_loyalty_id: UUID = Field(index=True, foreign_key="customerloyalty.id")
    entry_type: str  # earn | adjust | signup_bonus
    points_delta: int  # signed
    source_invoice_id: Optional[UUID] = Field(default=None, foreign_key="invoice.id")
    source_amount_cents: Optional[int] = None  # invoice total for rolling spend calc
    note: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, index=True)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class VswtWeeklyShopMetric(SQLModel, table=True):
    """One row per VSWT shop per week, parsed from Mister Minit HQ's weekly regional export.

    Shared regional reference data, not tenant-scoped: `shop_number` matches `Tenant.shop_number`
    so a logged-in shop's own row can be found without a picker, but ranking needs every shop's
    row for the week, so reads are not filtered by tenant_id the way most tables are.
    """
    __tablename__ = "vswt_weekly_shop_metric"
    __table_args__ = (
        UniqueConstraint("week_seq", "shop_number", name="uq_vswtweeklyshopmetric_week_shop"),
    )
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    week_seq: int = Field(index=True)
    shop_number: str = Field(index=True, max_length=10)
    shop_name: Optional[str] = None
    area_num: Optional[str] = None
    area_name: Optional[str] = None
    store_format: Optional[str] = None  # FR | CO | FR-CLOSED | CO-CLOSED
    comp_status: Optional[str] = None  # Comp | Non Comp | MV

    budget_sales_target: Optional[float] = None
    sales_ty: Optional[float] = None
    sales_ly: Optional[float] = None
    sales_pct_change: Optional[float] = None
    customer_ty: Optional[float] = None
    customer_ly: Optional[float] = None
    customer_pct_change: Optional[float] = None
    jobs_ty: Optional[float] = None
    jobs_ly: Optional[float] = None
    jobs_pct_change: Optional[float] = None
    jobs_per_100: Optional[float] = None
    keys_per_100: Optional[float] = None
    engrave_per_100: Optional[float] = None
    auto_remote_per_100: Optional[float] = None
    sharpen_per_100: Optional[float] = None
    shoe_per_100: Optional[float] = None
    jewellery_repairs_per_100: Optional[float] = None
    shoe_sales_ty: Optional[float] = None
    shoe_jobs_ty: Optional[float] = None
    key_sales_ty: Optional[float] = None
    key_jobs_ty: Optional[float] = None
    engrave_sales_ty: Optional[float] = None
    engrave_jobs_ty: Optional[float] = None
    watch_sales_ty: Optional[float] = None
    watch_jobs_ty: Optional[float] = None
    merch_sales_ty: Optional[float] = None
    merch_jobs_ty: Optional[float] = None
    auto_key_jobs_ty: Optional[float] = None
    gg_remotes_jobs_ty: Optional[float] = None
    watch_batt_fitted_jobs_ty: Optional[float] = None
    watch_band_jobs_ty: Optional[float] = None
    third_party_watch_repair_jobs_ty: Optional[float] = None
    watch_repair_jobs_ty: Optional[float] = None
    sharpening_jobs_ty: Optional[float] = None
    jewellery_serv_jobs_ty: Optional[float] = None

    source_filename: Optional[str] = None
    uploaded_by_tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id", ondelete="SET NULL")
    uploaded_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VswtReportTarget(SQLModel, table=True):
    """A tenant-owned target for one VSWT metric.

    Targets used to live in browser localStorage. Persisting them here makes them available to
    every device and every manager in the shop, and lets scheduled reports use the same goals.
    """
    __tablename__ = "vswt_report_target"
    __table_args__ = (
        UniqueConstraint("tenant_id", "shop_number", "metric_key", name="uq_vswt_target_tenant_shop_metric"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shop_number: str = Field(index=True, max_length=10)
    metric_key: str = Field(max_length=64)
    target_value: float
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VswtWeekAnnotation(SQLModel, table=True):
    """Tenant-private context for an unusual reporting week."""
    __tablename__ = "vswt_week_annotation"
    __table_args__ = (
        UniqueConstraint("tenant_id", "shop_number", "week_seq", name="uq_vswt_annotation_tenant_shop_week"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shop_number: str = Field(index=True, max_length=10)
    week_seq: int = Field(index=True)
    event_type: str = Field(default="other", max_length=32)
    note: str = Field(max_length=500)
    #: A week that should not count towards this shop's rolling baselines
    #: (flooding, refit, centre closure) — so one bad week doesn't poison the
    #: next quarter's comparisons.
    exclude_from_baselines: bool = Field(default=False)
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VswtRegionWeekAnnotation(SQLModel, table=True):
    """A note on a whole region's week, written once by HQ or the regional
    manager and shown on every shop in the region — because "centre closed
    Tuesday" almost never applies to one shop alone."""
    __tablename__ = "vswt_region_week_annotation"
    __table_args__ = (
        UniqueConstraint("region_id", "week_seq", name="uq_vswt_region_annotation_region_week"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    region_id: UUID = Field(index=True, foreign_key="region.id")
    week_seq: int = Field(index=True)
    event_type: str = Field(default="other", max_length=32)
    note: str = Field(max_length=500)
    exclude_from_baselines: bool = Field(default=False)
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MobileKpiDailySnapshot(SQLModel, table=True):
    """Frozen 21:00 local trade-day KPI row for one mobile operator."""

    __tablename__ = "mobile_kpi_daily_snapshot"
    __table_args__ = (
        UniqueConstraint(
            "parent_account_id",
            "operator_tenant_id",
            "trade_date",
            name="uq_mobile_kpi_daily_parent_op_date",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    operator_tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    trade_date: date = Field(index=True)
    payload_json: str
    compiled_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MobileKpiWeeklySnapshot(SQLModel, table=True):
    """Frozen Saturday operating-week KPI pack for one parent network."""

    __tablename__ = "mobile_kpi_weekly_snapshot"
    __table_args__ = (
        UniqueConstraint("parent_account_id", "week_start_ymd", name="uq_mobile_kpi_weekly_parent_week"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(index=True, foreign_key="parentaccount.id")
    week_start_ymd: str = Field(max_length=10, index=True)
    week_end_ymd: str = Field(max_length=10)
    payload_json: str
    csv_sha256: Optional[str] = Field(default=None, max_length=64)
    emailed_at: Optional[datetime] = None
    compiled_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HqSettings(SQLModel, table=True):
    """Per-HQ configuration: one row per parent account that acts as a company HQ.

    This is what makes "Minit" one HQ among many instead of a hard-coded
    special case. Minit's row is seeded to match what the code does today;
    every later company gets its own row (branding, modules, shop plans)
    without touching code. Rows are read through ``app.hq_settings``.
    """

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", unique=True, index=True, ondelete="CASCADE")
    #: Stable key for the company, e.g. "minit". Never shown to customers.
    product_key: str = Field(max_length=40, index=True)
    display_name: str = Field(max_length=200)
    logo_url: Optional[str] = Field(default=None, max_length=2000)
    brand_color: Optional[str] = Field(default=None, max_length=20)
    #: JSON list of module keys switched on for this HQ (see app.hq_settings.HQ_MODULES).
    modules_json: str = Field(default="[]")
    #: JSON list of plan codes this HQ's shops may hold.
    site_plans_json: str = Field(default="[]")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ── HQ shoe catalogue and stock (Birkenstock-style HQs) ───────────────────────
# These tables belong to an HQ (parent account), not to a shop, so they carry
# parent_account_id instead of tenant_id and are read through an unscoped session.

class StockPart(SQLModel, table=True):
    """A repair part the HQ tracks (footbed, sole, buckle...). ``sku`` is what a scan reads."""
    __table_args__ = (UniqueConstraint("parent_account_id", "sku", name="uq_stockpart_parent_sku"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    sku: str = Field(max_length=80, index=True)
    name: str = Field(max_length=200)
    part_type: Optional[str] = Field(default=None, max_length=40)  # footbed | sole | upper | buckle | liner | other
    cost_cents: int = 0
    reorder_level: int = 0
    active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HqShoeModel(SQLModel, table=True):
    """A style the HQ sells and repairs (Arizona, Boston...)."""
    __table_args__ = (UniqueConstraint("parent_account_id", "name", name="uq_hqshoemodel_parent_name"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    name: str = Field(max_length=120)
    category: Optional[str] = Field(default=None, max_length=40)  # sandal | clog | shoe | boot | slipper | kids | work
    active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HqShoeModelPart(SQLModel, table=True):
    """Parts a model uses. ``size`` empty means every size; a set size overrides for that size only."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    model_id: UUID = Field(foreign_key="hqshoemodel.id", index=True, ondelete="CASCADE")
    part_id: UUID = Field(foreign_key="stockpart.id", index=True, ondelete="CASCADE")
    size: Optional[str] = Field(default=None, max_length=40)
    quantity: int = 1


class StockLocation(SQLModel, table=True):
    """A place that holds stock: a workshop, a branded shop or a warehouse. May be linked to a shop account."""
    __table_args__ = (UniqueConstraint("parent_account_id", "name", name="uq_stocklocation_parent_name"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    name: str = Field(max_length=120)
    kind: str = Field(default="workshop", max_length=20)  # workshop | store | warehouse
    tenant_id: Optional[UUID] = Field(default=None, foreign_key="tenant.id", index=True, ondelete="SET NULL")
    active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StockLevel(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("location_id", "part_id", name="uq_stocklevel_location_part"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    location_id: UUID = Field(foreign_key="stocklocation.id", index=True, ondelete="CASCADE")
    part_id: UUID = Field(foreign_key="stockpart.id", index=True, ondelete="CASCADE")
    quantity: int = 0
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StockTransfer(SQLModel, table=True):
    """Stock moving between two locations: in_transit until the destination scans it in."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    from_location_id: UUID = Field(foreign_key="stocklocation.id", index=True)
    to_location_id: UUID = Field(foreign_key="stocklocation.id", index=True)
    status: str = Field(default="in_transit", max_length=20, index=True)  # in_transit | received | cancelled
    note: Optional[str] = None
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    received_at: Optional[datetime] = None


class StockTransferLine(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    transfer_id: UUID = Field(foreign_key="stocktransfer.id", index=True, ondelete="CASCADE")
    part_id: UUID = Field(foreign_key="stockpart.id")
    quantity: int
    received_quantity: int = 0


class StockMovement(SQLModel, table=True):
    """Ledger of every stock change. ``quantity`` is signed from ``location_id``'s point of view."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    location_id: UUID = Field(foreign_key="stocklocation.id", index=True)
    part_id: UUID = Field(foreign_key="stockpart.id", index=True)
    quantity: int
    kind: str = Field(max_length=20, index=True)  # receive | adjust | transfer_out | transfer_in | use | sync
    transfer_id: Optional[UUID] = Field(default=None, foreign_key="stocktransfer.id")
    shoe_repair_job_id: Optional[UUID] = Field(default=None, foreign_key="shoerepairjob.id", index=True)
    note: Optional[str] = None
    user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ShoeJobPartUse(SQLModel, table=True):
    """A part used on a shoe repair job (shop-side record; the stock deduction is in StockMovement)."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    tenant_id: UUID = Field(index=True, foreign_key="tenant.id", ondelete="CASCADE")
    shoe_repair_job_id: UUID = Field(index=True, foreign_key="shoerepairjob.id", ondelete="CASCADE")
    part_id: UUID = Field(foreign_key="stockpart.id")
    location_id: UUID = Field(foreign_key="stocklocation.id")
    quantity: int = 1
    created_by_user_id: Optional[UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HqPurchaseRecord(SQLModel, table=True):
    """A sale in the HQ's own shops (imported), so staff can look up a customer's purchase for warranty and repair intake."""
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    parent_account_id: UUID = Field(foreign_key="parentaccount.id", index=True, ondelete="CASCADE")
    purchase_ref: str = Field(max_length=120, index=True)
    purchase_date: Optional[date] = None
    store: Optional[str] = Field(default=None, max_length=120)
    customer_name: Optional[str] = Field(default=None, max_length=200, index=True)
    customer_email: Optional[str] = Field(default=None, max_length=254, index=True)
    customer_phone: Optional[str] = Field(default=None, max_length=40, index=True)
    model_name: Optional[str] = Field(default=None, max_length=120)
    size: Optional[str] = Field(default=None, max_length=40)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
