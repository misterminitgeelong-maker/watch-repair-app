"""Shop staff sign-in: shop number + registered mobile + texted code."""

import os
from pathlib import Path
from uuid import UUID, uuid4

_TEST_DB = Path(__file__).with_name(f"test_shop_staff_login_{uuid4().hex}.db")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB.as_posix()}")
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production")
os.environ.setdefault("APP_ENV", "test")

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import sms
from app.database import create_db_and_tables, engine
from app.main import app
from app.models import RefreshSession, ShopStaffPhone, Tenant, User

create_db_and_tables()
client = TestClient(app)


def _bootstrap(slug: str, email: str, plan_code: str) -> None:
    res = client.post(
        "/v1/auth/bootstrap",
        json={
            "tenant_name": f"Tenant {slug}",
            "tenant_slug": slug,
            "owner_email": email,
            "owner_full_name": "Owner",
            "owner_password": "pass123456",
            "plan_code": plan_code,
        },
    )
    assert res.status_code == 200, res.text


def _hq_headers(slug: str, email: str) -> dict:
    res = client.post("/v1/auth/login", json={"tenant_slug": slug, "email": email, "password": "pass123456"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
def sent_codes(monkeypatch):
    sent: list[tuple[str, str]] = []

    def fake(session, *, tenant_id, to_phone, shop_name, code):
        sent.append((to_phone, code))
        return "sent"

    monkeypatch.setattr(sms, "send_shop_staff_login_code", fake)
    return sent


@pytest.fixture
def shop():
    suffix = uuid4().hex[:8]
    hq_slug, hq_email, shop_slug = f"hq-{suffix}", f"hq-{suffix}@test.local", f"shop-{suffix}"
    _bootstrap(hq_slug, hq_email, "pro")
    hq = _hq_headers(hq_slug, hq_email)
    created = client.post(
        "/v1/parent-accounts/me/create-tenant",
        headers=hq,
        json={"tenant_name": f"Retail {suffix}", "tenant_slug": shop_slug, "plan_code": "booking_only"},
    )
    assert created.status_code == 200, created.text
    sites = client.get("/v1/parent-accounts/me/sites", headers=hq, params={"plan_kind": "all"}).json()
    tenant_id = next(s["tenant_id"] for s in sites["sites"] if s["tenant_slug"] == shop_slug)
    number = str(int(uuid4().int % 9_000_000) + 1_000_000)
    with Session(engine) as s:
        t = s.get(Tenant, UUID(tenant_id))
        t.shop_number = number
        s.add(t)
        s.commit()
    return {"hq": hq, "tenant_id": tenant_id, "number": number}


def _add(shop, name="Sam", mobile="0412 345 678"):
    return client.post(
        f"/v1/parent-accounts/me/sites/{shop['tenant_id']}/staff-phones",
        headers=shop["hq"],
        json={"full_name": name, "mobile": mobile},
    )


def test_registered_mobile_signs_in_with_texted_code(shop, sent_codes):
    assert _add(shop).status_code == 201
    r = client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "+61412345678"})
    assert r.status_code == 200 and r.json()["sent"] is True
    assert len(sent_codes) == 1
    to_phone, code = sent_codes[0]
    assert to_phone == "0412345678"
    v = client.post(
        "/v1/public/shop-login/verify",
        json={"shop_number": shop["number"], "mobile": "0412345678", "code": code},
    )
    assert v.status_code == 200, v.text
    token = v.json()["access_token"]
    me = client.get("/v1/auth/session", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    assert me.json()["tenant_id"] == shop["tenant_id"]
    # 30-day session
    with Session(engine) as s:
        rs = s.exec(select(RefreshSession).where(RefreshSession.tenant_id == UUID(shop["tenant_id"]))).all()
        staff = [r for r in rs if (r.expires_at.replace(tzinfo=None) - r.created_at.replace(tzinfo=None)).days >= 29]
        assert staff
    # the code works once
    again = client.post(
        "/v1/public/shop-login/verify",
        json={"shop_number": shop["number"], "mobile": "0412345678", "code": code},
    )
    assert again.status_code == 401


def test_shop_number_alone_or_unregistered_mobile_never_signs_in(shop, sent_codes):
    _add(shop)
    r = client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0499999999"})
    assert r.status_code == 200 and r.json()["sent"] is True  # same answer, nothing sent
    assert sent_codes == []
    v = client.post(
        "/v1/public/shop-login/verify",
        json={"shop_number": shop["number"], "mobile": "0499999999", "code": "123456"},
    )
    assert v.status_code == 401
    # wrong shop number with a registered mobile
    r2 = client.post("/v1/public/shop-login/request-code", json={"shop_number": "99999999", "mobile": "0412345678"})
    assert r2.status_code == 200 and sent_codes == []


def test_wrong_codes_lock_the_number(shop, sent_codes):
    _add(shop)
    client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0412345678"})
    _, code = sent_codes[0]
    wrong = "000000" if code != "000000" else "111111"
    body = {"shop_number": shop["number"], "mobile": "0412345678", "code": wrong}
    statuses = [client.post("/v1/public/shop-login/verify", json=body).status_code for _ in range(6)]
    assert set(statuses) == {401}
    # the real code no longer works once attempts on it are used up
    good = client.post("/v1/public/shop-login/verify", json={**body, "code": code})
    assert good.status_code == 401


def test_code_requests_are_capped_per_number(shop, sent_codes):
    _add(shop)
    for _ in range(6):
        client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0412345678"})
    assert len(sent_codes) == 4


def test_max_six_numbers_per_shop_and_duplicates_rejected(shop):
    assert _add(shop, "A", "0411111111").status_code == 201
    assert _add(shop, "A again", "0411 111 111").status_code == 409
    assert _add(shop, "B", "0422222222").status_code == 201
    for i in range(4):
        assert _add(shop, f"P{i}", f"04333333{i:02d}").status_code == 201
    assert _add(shop, "D", "0444444444").status_code == 409
    assert _add(shop, "E", "123456").status_code == 400


def test_removed_number_is_signed_out_and_cannot_sign_in(shop, sent_codes):
    created = _add(shop).json()
    client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0412345678"})
    _, code = sent_codes[0]
    token = client.post(
        "/v1/public/shop-login/verify",
        json={"shop_number": shop["number"], "mobile": "0412345678", "code": code},
    ).json()
    rm = client.delete(
        f"/v1/parent-accounts/me/sites/{shop['tenant_id']}/staff-phones/{created['id']}", headers=shop["hq"]
    )
    assert rm.status_code == 204
    refreshed = client.post("/v1/auth/refresh", json={"refresh_token": token["refresh_token"]})
    assert refreshed.status_code == 401
    sent_codes.clear()
    client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0412345678"})
    assert sent_codes == []
    # can be added back
    assert _add(shop).status_code == 201


def test_other_hq_cannot_manage_a_shops_numbers(shop):
    suffix = uuid4().hex[:8]
    _bootstrap(f"hq-{suffix}", f"hq-{suffix}@test.local", "pro")
    other = _hq_headers(f"hq-{suffix}", f"hq-{suffix}@test.local")
    r = client.post(
        f"/v1/parent-accounts/me/sites/{shop['tenant_id']}/staff-phones",
        headers=other,
        json={"full_name": "X", "mobile": "0412345678"},
    )
    assert r.status_code in (403, 404)


def test_bulk_import_reports_bad_rows_and_keeps_good_ones(shop):
    csv_body = (
        "shop_number,name,mobile\n"
        f"{shop['number']},Jo,0455555555\n"
        f"{shop['number']},Jo again,0455555555\n"
        "00000000,Nobody,0466666666\n"
        f"{shop['number']},Bad,12\n"
    )
    r = client.post(
        "/v1/parent-accounts/me/shop-staff-phones/import",
        headers=shop["hq"],
        files={"file": ("staff.csv", csv_body.encode(), "text/csv")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["added"] == 1 and body["skipped"] == 3
    listed = client.get(
        f"/v1/parent-accounts/me/sites/{shop['tenant_id']}/staff-phones", headers=shop["hq"]
    ).json()
    assert [p["mobile"] for p in listed] == ["0455555555"]


def test_shop_page_info_only_for_shops_with_staff(shop):
    assert client.get(f"/v1/public/shop-login/shop/{shop['number']}").status_code == 404
    _add(shop)
    r = client.get(f"/v1/public/shop-login/shop/{shop['number']}")
    assert r.status_code == 200 and r.json()["shop_number"] == shop["number"]


def test_unregistered_mobile_asks_to_join_and_colleague_approves(shop, sent_codes, monkeypatch):
    _add(shop, "Sam", "0412345678")
    texts = []
    monkeypatch.setattr(sms, "send_shop_staff_join_request", lambda session, **kw: texts.append(kw))
    r = client.post(
        "/v1/public/shop-login/join-request",
        json={"shop_number": shop["number"], "mobile": "0477000111", "full_name": "Newbie"},
    )
    assert r.status_code == 200
    assert len(texts) == 1 and texts[0]["to_phone"] == "0412345678"
    # nothing opens until approved
    client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0477000111"})
    assert sent_codes == []
    token = texts[0]["link"].rsplit("/", 1)[1]
    info = client.get(f"/v1/public/shop-login/join/{token}").json()
    assert info["full_name"] == "Newbie" and info["status"] == "pending"
    ok = client.post(f"/v1/public/shop-login/join/{token}/approve")
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert client.post(f"/v1/public/shop-login/join/{token}/approve").status_code == 410
    client.post("/v1/public/shop-login/request-code", json={"shop_number": shop["number"], "mobile": "0477000111"})
    assert len(sent_codes) == 1


def test_join_request_for_unknown_shop_or_duplicate_does_nothing(shop, monkeypatch):
    _add(shop)
    texts = []
    monkeypatch.setattr(sms, "send_shop_staff_join_request", lambda session, **kw: texts.append(kw))
    body = {"mobile": "0477000222", "full_name": "X"}
    assert client.post("/v1/public/shop-login/join-request", json={**body, "shop_number": "99999999"}).status_code == 200
    assert texts == []
    for _ in range(2):
        client.post("/v1/public/shop-login/join-request", json={**body, "shop_number": shop["number"]})
    assert len(texts) == 1  # same number can't spam colleagues


def test_support_office_can_decide_a_join_request(shop, monkeypatch):
    _add(shop)
    monkeypatch.setattr(sms, "send_shop_staff_join_request", lambda session, **kw: None)
    client.post(
        "/v1/public/shop-login/join-request",
        json={"shop_number": shop["number"], "mobile": "0477000333", "full_name": "Pat"},
    )
    base = f"/v1/parent-accounts/me/sites/{shop['tenant_id']}/staff-join-requests"
    pending = client.get(base, headers=shop["hq"]).json()
    assert [p["mobile"] for p in pending] == ["0477000333"]
    assert client.post(f"{base}/{pending[0]['id']}/approve", headers=shop["hq"]).status_code == 204
    phones = client.get(f"/v1/parent-accounts/me/sites/{shop['tenant_id']}/staff-phones", headers=shop["hq"]).json()
    assert "0477000333" in [p["mobile"] for p in phones]
