import logging
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from . import seo
from .frontend_assets import RetainedFrontendAssets
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from .logging_config import configure_logging
from .log_redaction import redact_path
from .idempotency import MutationIdempotencyMiddleware
from .upload_limits import RequestBodyLimitMiddleware
from .config import settings, validate_runtime_config, sentry_dsn_looks_valid, sentry_release
from .database import create_db_and_tables, engine
from .sweeps import enabled_sweeps, start_sweep_threads
from .limiter import limiter
from .routes.auth import router as auth_router
from .routes.card_payment_issues import router as card_payment_issues_router
from .routes.me import router as me_router
from .routes.devices import router as devices_router
from .push import install_push_hooks
from .routes.customers import router as customer_router
from .routes.repair_jobs import router as repair_job_router
from .routes.quotes import router as quote_router
from .routes.invoices import router as invoice_router
from .routes.work_logs import router as work_log_router
from .routes.attachments import router as attachment_router
from .routes.csv_import import router as csv_import_router
from .routes.reports import router as report_router
from .routes.vswt_reports import router as vswt_reports_router
from .routes.inbox import router as inbox_router
from .routes.client_config import router as client_config_router
from .routes.sms_usage import router as sms_usage_router
from .routes.public_jobs import router as public_jobs_router
from .routes.customer_portal_public import router as customer_portal_public_router
from .routes.users import router as users_router
from .routes.platform_admin import router as platform_admin_router
from .routes.shoe_catalogue import router as shoe_catalogue_router
from .routes.watch_catalogue import router as watch_catalogue_router
from .routes.shoe_repair_jobs import router as shoe_repair_jobs_router
from .routes.auto_key_jobs import router as auto_key_jobs_router
from .routes.revenue_control import router as revenue_control_router
from .routes.customer_accounts import router as customer_accounts_router
from .routes.parent_accounts import link_requests_router as network_link_requests_router
from .routes.parent_accounts import router as parent_accounts_router
from .routes.hq_account_support import router as hq_account_support_router
from .routes.shop_owner_invites import router as shop_owner_invites_router
from .routes.shop_staff_login import hq_router as shop_staff_hq_router, public_router as shop_staff_login_router
from .routes.hq_owner_invites import router as hq_owner_invites_router
from .routes.platform_hqs import router as platform_hqs_router
from .routes.hq_config import router as hq_config_router
from .routes.parent_shoe_operations import router as parent_shoe_operations_router
from .routes.hq_stock import hq_router as hq_stock_router, shop_router as shop_stock_router
from .routes.parent_operations import router as parent_operations_router
from .routes.parent_network_admin import router as parent_network_admin_router
from .routes.parent_regions import router as parent_regions_router
from .routes.hq_billing import router as hq_billing_router
from .routes.billing import router as billing_router
from .routes.xero_billing import router as xero_billing_router
from .routes.xero_webhook import router as xero_webhook_router
from .routes.stocktakes import router as stocktake_router
from .routes.prospects import router as prospects_router
from .routes.mobile_lead_ingest import router as mobile_lead_ingest_router
from .routes.inbound_email import public_router as inbound_email_public_router, hq_router as inbound_email_hq_router
from .routes.shop_mobile_bookings import router as shop_mobile_bookings_router
from .routes.vehicle_lookup import router as vehicle_lookup_router
from .routes.vehicle_key_specs import router as vehicle_key_specs_router
from .routes.mobile_services_pricing import router as mobile_services_pricing_router
from .routes.maps_routing import router as maps_routing_router
from .routes.custom_services import router as custom_services_router
from .routes.toolkit import router as toolkit_router
from .routes.loyalty import router as loyalty_router
from .routes.intake_dispatch import router as intake_dispatch_router
from .routes.prospect_leads import router as prospect_leads_router
from .routes.customer_orders import router as customer_orders_router
from .routes.sms_webhook import router as sms_webhook_router
from .routes.shop_settings import router as shop_settings_router
from .routes.global_search import router as global_search_router
from .routes.tenant_qol import router as tenant_qol_router
from .routes.engraving import router as engraving_router, public_router as engraving_public_router
from .routes.network_messages import router as network_messages_router
from .routes.network_community import router as network_community_router

from .startup_seed import ensure_demo_auto_key_addresses, ensure_demo_b2b_accounts, ensure_demo_parent_account, ensure_demo_supplemental_data, ensure_demo_tenant, ensure_minit_pilot_if_enabled, ensure_platform_admin_account, ensure_suburbs_seeded, ensure_testing_tenant, get_seed_status, seed_from_csv_if_empty

_SENTRY_ENABLED = False
sentry_sdk = None


# Before anything else in this module logs, so startup records are not lost.
configure_logging()


def _init_sentry() -> None:
    """Initialise Sentry if configured. A bad DSN must not prevent the app from binding a port."""
    global _SENTRY_ENABLED, sentry_sdk
    dsn = getattr(settings, "sentry_dsn", "").strip()
    if not dsn:
        return
    startup_log = logging.getLogger("mainspring.startup")
    if not sentry_dsn_looks_valid(dsn):
        startup_log.warning("Ignoring malformed SENTRY_DSN; continuing without Sentry")
        return
    try:
        import sentry_sdk as sentry_mod
        sentry_mod.init(
            dsn=dsn,
            traces_sample_rate=0.1,
            environment=getattr(settings, "app_env", "production"),
            release=sentry_release(),
        )
        sentry_mod.set_tag("component", "api")
        sentry_sdk = sentry_mod
        _SENTRY_ENABLED = True
    except Exception:
        startup_log.warning("Sentry.init failed; continuing without Sentry", exc_info=True)


_init_sentry()


def _should_run_sweeps_here() -> bool:
    """Whether this web process owns the background sweeps.

    True by default, which is how this has always run. Setting
    RUN_SWEEPS_IN_WEB_PROCESS=false hands them to the `app.worker` service.
    Tests never run sweeps: they would fire real SMS and email paths.
    """
    return settings.run_sweeps_in_web_process and settings.app_env != "test"


# Never set in the web process: the sweeps live as long as it does, and the
# platform stops the container. It exists so the sweep loops take the same
# stoppable form here as they do in the worker.
_sweep_stop = threading.Event()


def _run_optional_startup_tasks() -> None:
    """Run demo/bootstrap maintenance without blocking container health checks."""
    startup_logger = logging.getLogger("mainspring.startup")
    try:
        from sqlmodel import select as _select
        from .models import Tenant as _Tenant
        from .regions import apply_au_state_timezone, apply_nz_defaults_from_placement

        # Existing shops HQ placed in an NZ region get NZD / Pacific/Auckland (idempotent).
        with Session(engine) as session:
            changed = 0
            for tenant in session.exec(_select(_Tenant).where(_Tenant.is_minit == True)):  # noqa: E712
                if apply_nz_defaults_from_placement(tenant) | apply_au_state_timezone(tenant):
                    session.add(tenant)
                    changed += 1
            session.commit()
            if changed:
                startup_logger.info("Preset NZ / state timezone defaults on %d shops", changed)
    except Exception:
        startup_logger.exception("NZ default backfill failed.")
    if not settings.startup_seed_enabled and not settings.minit_seed_enabled:
        return
    try:
        with Session(engine) as session:
            if settings.startup_seed_enabled:
                demo_tenant = ensure_demo_tenant(session)
                ensure_demo_b2b_accounts(session, demo_tenant)
                ensure_demo_auto_key_addresses(session, demo_tenant.id)
                ensure_demo_parent_account(session, demo_tenant)
                # Demo mobile calendar/status refresh runs on demo-seed (auth), not every API restart, so local reschedules persist.
                session.commit()
                ensure_testing_tenant(session)
                ensure_platform_admin_account(session)
                ensure_suburbs_seeded(session)
                seed_from_csv_if_empty(session)
                ensure_demo_supplemental_data(session)
                session.commit()
            minit_status = ensure_minit_pilot_if_enabled(session)
            if minit_status:
                startup_logger.info("Minit pilot seed: %s", minit_status)
        startup_logger.info("Optional startup tasks completed.")
    except Exception:
        startup_logger.exception("Optional startup tasks failed.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail fast on unsafe production config before any startup side effects.
    validate_runtime_config()
    if settings.auto_create_schema_on_startup:
        create_db_and_tables()
    try:
        # Clear startup failure if schema is missing and AUTO_CREATE_SCHEMA_ON_STARTUP is off.
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM alembic_version LIMIT 1"))
    except OperationalError as exc:
        raise RuntimeError(
            "Database schema is missing or out of date. Run 'alembic upgrade head' "
            "in backend/ before starting the app. "
            "For dev-only auto bootstrap, set AUTO_CREATE_SCHEMA_ON_STARTUP=true."
        ) from exc

    logging.getLogger("mainspring.startup").info(
        "Database schema check passed; scheduling optional startup tasks."
    )
    threading.Thread(
        target=_run_optional_startup_tasks,
        name="mainspring-startup-seed",
        daemon=True,
    ).start()
    if _should_run_sweeps_here():
        # Default: the sweeps run here, exactly as they always have. Setting
        # RUN_SWEEPS_IN_WEB_PROCESS=false hands them to the `app.worker` service
        # instead; the advisory locks make running both at once safe, so the two
        # can overlap during a deploy.
        sweeps = enabled_sweeps()
        logging.getLogger("mainspring.startup").info(
            "Starting %d background sweep(s) in the web process: %s",
            len(sweeps),
            ", ".join(sw.name for sw in sweeps),
        )
        start_sweep_threads(sweeps, _sweep_stop)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Multi-tenant API for watch, shoe, and auto-key repair shops. Handles customers, jobs, quotes, approvals, invoices, and billing.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(MutationIdempotencyMiddleware)
app.add_middleware(RequestBodyLimitMiddleware, max_bytes=settings.max_request_body_bytes)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Request ID and logging (method, path, status, duration, request_id)
logger = logging.getLogger("mainspring.requests")
REQUEST_ID_HEADER = "X-Request-ID"
SLOW_REQUEST_WARN_MS = 750.0
CRITICAL_ALERT_PATH_PREFIXES: tuple[str, ...] = (
    "/v1/public/auto-key-intake/",
    "/v1/public/auto-key-booking/",
    "/v1/public/auto-key-invoice/",
    "/v1/auto-key-jobs/day-before-reminders",
)
CRITICAL_ALERT_PATH_SUBSTRINGS: tuple[str, ...] = ("/v1/auto-key-jobs/invoices/",)

#: Customer-facing single-use links sent by SMS. A 404 (superseded or expired) or
#: 410 (already used, e.g. an intake form that was submitted) is the designed
#: outcome for a link opened again, not a failure.
PUBLIC_LINK_PATH_PREFIXES: tuple[str, ...] = (
    "/v1/public/auto-key-intake/",
    "/v1/public/auto-key-booking/",
    "/v1/public/auto-key-invoice/",
)


def _is_spent_public_link(path: str, status_code: int) -> bool:
    """True for a 404 on a single-use customer link — expected, not a failure.

    A customer re-tapping an SMS link, refreshing after submitting, or a carrier /
    security scanner fetching the URL all land here. Alerting on it buries the real
    failures (5xx, and the 4xx that do mean something: 422 for a broken request
    contract, 429 for a customer being rate-limited) under routine traffic.
    """
    return status_code in (404, 410) and path.startswith(PUBLIC_LINK_PATH_PREFIXES)


def _classify_critical_workflow(path: str, method: str) -> str | None:
    if path == "/v1/auto-key-jobs/day-before-reminders":
        return "day_before_reminder_failure"
    if path.startswith("/v1/public/auto-key-intake/"):
        return "quick_intake_failure"
    if path.startswith("/v1/public/auto-key-booking/"):
        return "public_booking_failure"
    if path.startswith("/v1/public/auto-key-invoice/"):
        return "public_invoice_failure"
    if "/v1/auto-key-jobs/invoices/" in path and method.upper() == "PATCH":
        return "invoice_update_failure"
    if "/v1/auto-key-jobs/invoices/" in path:
        return "invoice_workflow_failure"
    return None


@app.middleware("http")
async def request_id_and_log(request: Request, call_next):
    request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    response.headers[REQUEST_ID_HEADER] = request_id
    response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
    logger.info(
        "%s %s %s %.2fms request_id=%s",
        request.method,
        redact_path(request.url.path),
        response.status_code,
        duration_ms,
        request_id,
    )
    if duration_ms >= SLOW_REQUEST_WARN_MS:
        logger.warning(
            "SLOW_REQUEST %s %s %s %.2fms request_id=%s",
            request.method,
            redact_path(request.url.path),
            response.status_code,
            duration_ms,
            request_id,
        )
    if response.status_code >= 400:
        path = request.url.path
        critical_path = path.startswith(CRITICAL_ALERT_PATH_PREFIXES) or any(part in path for part in CRITICAL_ALERT_PATH_SUBSTRINGS)
        if critical_path and _is_spent_public_link(path, response.status_code):
            # Still traceable in the request log, just not an alert.
            logger.info(
                "PUBLIC_LINK_SPENT %s %s %s request_id=%s",
                request.method,
                redact_path(path),
                response.status_code,
                request_id,
            )
        elif critical_path:
            workflow_type = _classify_critical_workflow(path, request.method) or "critical_workflow_failure"
            logger.error(
                "CRITICAL_WORKFLOW_FAILURE type=%s %s %s %s request_id=%s",
                workflow_type,
                request.method,
                redact_path(path),
                response.status_code,
                request_id,
            )
            if _SENTRY_ENABLED and sentry_sdk is not None:
                with sentry_sdk.push_scope() as scope:
                    scope.set_tag("critical_workflow", workflow_type)
                    scope.set_tag("http.status_code", str(response.status_code))
                    scope.set_extra("request_id", request_id)
                    scope.set_extra("request_path", redact_path(path))
                    scope.set_extra("request_method", request.method)
                    sentry_sdk.capture_message(
                        f"CRITICAL_WORKFLOW_FAILURE type={workflow_type} {request.method} {redact_path(path)} status={response.status_code} request_id={request_id}",
                        level="error",
                    )
    return response


_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Nothing here is meant to be framed; public quote-approval pages being
    # frameable made clickjacking an approve/pay button possible.
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Permissions-Policy": "camera=(self), geolocation=(self), microphone=()",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    ancestors = settings.key_enquiry_frame_ancestors.strip()
    embeddable = bool(ancestors) and request.url.path.startswith("/key-enquiry/")
    for name, value in _SECURITY_HEADERS.items():
        if embeddable and name == "X-Frame-Options":
            continue  # superseded by the CSP frame-ancestors list below
        if embeddable and name == "Content-Security-Policy":
            # The public enquiry form is the one page that may be embedded, and only by the listed sites.
            value = f"frame-ancestors {ancestors}"
        response.headers.setdefault(name, value)
    if settings.app_env == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Content-Disposition carries download filenames (e.g. the VSWT all-weeks workbook).
    expose_headers=["X-Total-Count", "Content-Disposition"],
)


@app.get("/v1/debug/demo-status")
def debug_demo_status():
    """Diagnostic: demo tenant state and B2B account count. Disabled in production."""
    if settings.app_env == "production":
        raise HTTPException(status_code=404, detail="Not found")
    from sqlmodel import select, func
    from .models import CustomerAccount, Tenant

    slug = (settings.startup_seed_tenant_slug or "myshop").strip().lower()
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.slug == slug)).first()
        if not tenant:
            return {"demo_tenant": None, "message": f"Demo tenant '{slug}' not found"}
        count = session.exec(
            select(func.count()).select_from(CustomerAccount).where(CustomerAccount.tenant_id == tenant.id)
        ).one()
        return {
            "demo_tenant": {
                "slug": tenant.slug,
                "id": str(tenant.id),
                "plan_code": tenant.plan_code,
            },
            "customer_account_count": int(count),
        }


@app.get("/v1/debug/sms-status")
def debug_sms_status():
    """Diagnostic: deployed commit, schema version, and inbound SMS routing stats. Disabled in production."""
    if settings.app_env == "production":
        raise HTTPException(status_code=404, detail="Not found")
    from datetime import datetime, timedelta, timezone
    from sqlmodel import select, func
    from .models import JobMessage, TenantEventLog

    git_commit = (
        os.environ.get("RAILWAY_GIT_COMMIT_SHA")
        or os.environ.get("GIT_COMMIT")
        or "unknown"
    )
    with Session(engine) as session:
        try:
            schema_version = session.connection().execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
        except Exception:
            schema_version = "unknown"

        day_ago = datetime.now(timezone.utc) - timedelta(hours=24)
        inbound_24h = int(session.exec(
            select(func.count()).select_from(JobMessage)
            .where(JobMessage.direction == "inbound")
            .where(JobMessage.created_at >= day_ago)
        ).one())
        reply_events_24h = int(session.exec(
            select(func.count()).select_from(TenantEventLog)
            .where(TenantEventLog.event_type == "customer_sms_reply")
            .where(TenantEventLog.created_at >= day_ago)
        ).one())
        last_inbound = session.exec(
            select(JobMessage)
            .where(JobMessage.direction == "inbound")
            .order_by(JobMessage.created_at.desc())
        ).first()
        last_inbound_info = None
        if last_inbound:
            from .models import AutoKeyJob, RepairJob, ShoeRepairJob

            ticket = None
            if last_inbound.repair_job_id:
                job = session.get(RepairJob, last_inbound.repair_job_id)
                ticket = f"watch #{job.job_number}" if job else None
            elif last_inbound.shoe_repair_job_id:
                job = session.get(ShoeRepairJob, last_inbound.shoe_repair_job_id)
                ticket = f"shoe #{job.job_number}" if job else None
            elif last_inbound.auto_key_job_id:
                job = session.get(AutoKeyJob, last_inbound.auto_key_job_id)
                ticket = f"mobile #{job.job_number}" if job else None
            last_inbound_info = {
                "received_at": last_inbound.created_at.isoformat(),
                "linked_ticket": ticket or "none (saved unlinked)",
            }

    return {
        "git_commit": git_commit,
        "schema_version": schema_version,
        "inbound_messages_saved_last_24h": inbound_24h,
        "inbox_sms_alerts_last_24h": reply_events_24h,
        "last_inbound_message": last_inbound_info,
        "note": (
            "If inbox_sms_alerts > 0 but inbound_messages_saved is 0, the running build "
            "predates the thread fix — check git_commit."
        ),
    }


@app.get("/v1/health")
def health():
    from sqlmodel import select
    from .config import settings
    from .models import Tenant
    git_commit = (
        os.environ.get("RAILWAY_GIT_COMMIT_SHA")
        or os.environ.get("GIT_COMMIT")
        or "unknown"
    )
    testing_configured = bool(
        (settings.testing_tenant_slug or "").strip()
        and (settings.testing_owner_email or "").strip()
        and settings.testing_owner_password
    )
    testing_tenant_exists = False
    if testing_configured:
        slug = (settings.testing_tenant_slug or "").strip().lower()
        with Session(engine) as session:
            testing_tenant_exists = session.exec(
                select(Tenant).where(Tenant.slug == slug)
            ).first() is not None
    demo_status = None
    try:
        demo_status = debug_demo_status()
    except Exception:
        pass

    body: dict[str, object] = {"status": "ok", "git_commit": git_commit}
    if settings.app_env != "production":
        # Seed and test-account details help local setup; in production they
        # only tell a stranger which test logins exist.
        body.update(
            startup_seed=get_seed_status(),
            testing_tenant_configured=testing_configured,
            testing_tenant_exists=testing_tenant_exists,
            demo=demo_status,
        )
    return body


@app.get("/v1/ready")
def ready():
    """Readiness: checks DB connectivity. Returns 503 if DB is unreachable."""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        from fastapi.responses import JSONResponse
        return JSONResponse(
            content={"status": "unhealthy", "detail": "Database unreachable"},
            status_code=503,
        )
    return {"status": "healthy"}


@app.get("/v1/seed-status")
def seed_status():
    return get_seed_status()


app.include_router(auth_router)
app.include_router(me_router)
app.include_router(devices_router)
install_push_hooks()
app.include_router(customer_router)
app.include_router(repair_job_router)
app.include_router(quote_router)
app.include_router(invoice_router)
app.include_router(work_log_router)
app.include_router(attachment_router)
app.include_router(csv_import_router)
app.include_router(report_router)
app.include_router(vswt_reports_router)
app.include_router(inbox_router)
app.include_router(client_config_router)
app.include_router(sms_usage_router)
app.include_router(card_payment_issues_router)
app.include_router(global_search_router)
app.include_router(tenant_qol_router)
app.include_router(public_jobs_router)
app.include_router(customer_portal_public_router)
app.include_router(mobile_lead_ingest_router)
app.include_router(inbound_email_public_router)
app.include_router(inbound_email_hq_router)
app.include_router(shop_mobile_bookings_router)
app.include_router(intake_dispatch_router)
app.include_router(users_router)
app.include_router(platform_admin_router)
app.include_router(shoe_catalogue_router)
app.include_router(watch_catalogue_router)
app.include_router(shoe_repair_jobs_router)
app.include_router(auto_key_jobs_router)
app.include_router(revenue_control_router)
app.include_router(customer_accounts_router)
app.include_router(parent_accounts_router)
app.include_router(hq_account_support_router)
app.include_router(network_link_requests_router)
app.include_router(shop_owner_invites_router)
app.include_router(shop_staff_login_router)
app.include_router(shop_staff_hq_router)
app.include_router(hq_owner_invites_router)
app.include_router(platform_hqs_router)
app.include_router(hq_config_router)
app.include_router(parent_shoe_operations_router)
app.include_router(hq_stock_router)
app.include_router(shop_stock_router)
app.include_router(parent_operations_router)
app.include_router(parent_network_admin_router)
app.include_router(parent_regions_router)
app.include_router(hq_billing_router)
app.include_router(billing_router)
app.include_router(xero_billing_router)
app.include_router(xero_webhook_router)
app.include_router(stocktake_router)
app.include_router(prospects_router)
app.include_router(prospect_leads_router)
app.include_router(vehicle_lookup_router)
app.include_router(vehicle_key_specs_router)
app.include_router(mobile_services_pricing_router)
app.include_router(maps_routing_router)
app.include_router(custom_services_router)
app.include_router(toolkit_router)
app.include_router(loyalty_router)
app.include_router(customer_orders_router)
app.include_router(sms_webhook_router)
app.include_router(shop_settings_router)
app.include_router(engraving_router)
app.include_router(network_messages_router)
app.include_router(network_community_router)
app.include_router(engraving_public_router)

# ---------- Serve the built React frontend ----------
_static = Path(settings.static_dir) if settings.static_dir else None
if _static and _static.is_dir():
    # Serve JS/CSS/assets at /assets
    app.mount("/assets", RetainedFrontendAssets(directory=str(_static / "assets")), name="frontend-assets")

    # Universal Links / App Links verification (Step 7) — must be application/json
    @app.get("/.well-known/assetlinks.json", include_in_schema=False)
    async def well_known_assetlinks():
        p = _static / ".well-known" / "assetlinks.json"
        if p.is_file():
            return FileResponse(str(p), media_type="application/json")
        return JSONResponse({"detail": "Not found"}, status_code=404)

    @app.get("/.well-known/apple-app-site-association", include_in_schema=False)
    async def well_known_apple_app_site_association():
        p = _static / ".well-known" / "apple-app-site-association"
        if p.is_file():
            return FileResponse(str(p), media_type="application/json")
        return JSONResponse({"detail": "Not found"}, status_code=404)

    # SPA fallback — any non-API path serves index.html
    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def spa_fallback(request: Request, full_path: str):
        # Never intercept API or docs paths
        if full_path.startswith("v1/") or full_path in ("docs", "openapi.json", "redoc"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        # Scanner probes (/.env, /joomla/.env, *.php, wp-*) get a real 404, never index.html.
        if seo.is_junk_path(full_path):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        file_path = (_static / full_path).resolve()
        # Never serve anything outside the built frontend folder (e.g. via ../ segments).
        if full_path and not file_path.is_relative_to(_static.resolve()):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if full_path and file_path.is_file():
            headers = None
            if full_path == "sw.js":
                headers = {
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Service-Worker-Allowed": "/",
                }
            elif full_path in ("manifest.json", "index.html"):
                headers = {"Cache-Control": "no-cache"}
            return FileResponse(str(file_path), headers=headers)
        index_path = _static / "index.html"
        headers = {"Cache-Control": "no-cache"}
        robots = seo.robots_header(full_path)
        if robots:
            headers["X-Robots-Tag"] = robots
        if index_path.is_file():
            return HTMLResponse(seo.render_index(index_path.read_text(encoding="utf-8"), full_path), headers=headers)
        return FileResponse(str(index_path), headers=headers)

