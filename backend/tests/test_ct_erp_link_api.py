"""ct-erp 綁定 API（api/ct_erp.py）

GET／POST／DELETE /api/ct-erp/link：登入的 CTOS 使用者只能動自己的那一條。
ct-erp 用 httpx.MockTransport 假裝；資料表用記憶體裡的假 store（同 test_ct_erp_service）。

驗收：成功、帳密錯（400）、ct-erp 舊版沒這個端點（502）、解除；
另外確認密碼不會出現在任何回應（含格式錯誤時 FastAPI 預設會把 body 原樣回顯的 422）與 log。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import ching_tech_os.api.auth as auth_api
import ching_tech_os.api.ct_erp as ct_erp_api
from ching_tech_os.models.auth import SessionData
from ching_tech_os.services import ct_erp
from tests.test_ct_erp_service import PASSWORD, TOKEN, FakeStore, _linked


def _session(user_id: int | None = 7, auth_type: str = "session") -> SessionData:
    now = datetime.now(timezone.utc)
    return SessionData(
        username="mei",
        password="ctos-login-password",
        nas_host="localhost",
        user_id=user_id,
        created_at=now,
        expires_at=now,
        role="user",
        auth_type=auth_type,
    )


@pytest.fixture
def store(monkeypatch):
    s = FakeStore()
    monkeypatch.setattr(ct_erp, "_fetch_link", s.fetch)
    monkeypatch.setattr(ct_erp, "_upsert_link", s.upsert)
    monkeypatch.setattr(ct_erp, "_delete_link", s.delete)
    monkeypatch.setattr(ct_erp, "_save_chat", s.save_chat)
    return s


@pytest.fixture
def erp(monkeypatch):
    class Erp:
        handler = None
        calls: list[httpx.Request] = []

    def _dispatch(request):
        Erp.calls.append(request)
        return Erp.handler(request)

    Erp.calls = []
    monkeypatch.setattr(ct_erp, "_transport", httpx.MockTransport(_dispatch))
    monkeypatch.setattr(ct_erp.settings, "ct_erp_url", "http://erp.test:8000")
    return Erp


def _app(session: SessionData) -> FastAPI:
    app = FastAPI()
    app.include_router(ct_erp_api.router)
    app.dependency_overrides[auth_api.get_current_session] = lambda: session
    return app


async def _call(session: SessionData, method: str, **kwargs) -> httpx.Response:
    async with AsyncClient(transport=ASGITransport(app=_app(session)), base_url="http://test") as client:
        return await client.request(method, "/api/ct-erp/link", **kwargs)


def _ok_link(request):
    return httpx.Response(
        200,
        json={"token": TOKEN, "expires_at": "2027-12-11T08:00:00+00:00",
              "username": "kuai", "display_name": "會計小美"},
    )


@pytest.mark.asyncio
async def test_get_when_not_linked(store):
    resp = await _call(_session(), "GET")
    assert resp.status_code == 200
    assert resp.json() == {"linked": False}


@pytest.mark.asyncio
async def test_get_when_linked_has_no_token(store):
    _linked(store)
    resp = await _call(_session(), "GET")
    assert resp.status_code == 200
    data = resp.json()
    assert data["linked"] is True
    assert data["erp_username"] == "kuai"
    assert data["erp_display_name"] == "會計小美"
    assert data["expires_at"]
    assert TOKEN not in resp.text
    assert "token" not in resp.text


@pytest.mark.asyncio
async def test_get_only_sees_own_link(store):
    _linked(store, user_id=99)
    resp = await _call(_session(user_id=7), "GET")
    assert resp.json() == {"linked": False}


@pytest.mark.asyncio
async def test_post_link_success(store, erp, caplog):
    erp.handler = _ok_link
    with caplog.at_level(logging.DEBUG):
        resp = await _call(_session(), "POST", json={"username": "kuai", "password": PASSWORD})
    assert resp.status_code == 200
    data = resp.json()
    assert data["linked"] is True
    assert data["erp_display_name"] == "會計小美"
    assert PASSWORD not in resp.text
    assert TOKEN not in resp.text
    assert PASSWORD not in caplog.text
    assert 7 in store.rows


@pytest.mark.asyncio
async def test_post_link_wrong_password_400(store, erp, caplog):
    erp.handler = lambda request: httpx.Response(401, json={"detail": "帳號或密碼錯誤"})
    with caplog.at_level(logging.DEBUG):
        resp = await _call(_session(), "POST", json={"username": "kuai", "password": PASSWORD})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "ct-erp 帳號或密碼錯誤"
    assert PASSWORD not in resp.text
    assert PASSWORD not in caplog.text
    assert store.rows == {}


@pytest.mark.asyncio
async def test_post_link_old_ct_erp_502(store, erp):
    erp.handler = lambda request: httpx.Response(404, json={"detail": "Not Found"})
    resp = await _call(_session(), "POST", json={"username": "kuai", "password": PASSWORD})
    assert resp.status_code == 502
    assert resp.json()["detail"] == "ct-erp 還沒更新到支援綁定的版本"
    assert PASSWORD not in resp.text


@pytest.mark.asyncio
async def test_post_link_unreachable_502(store, erp):
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    erp.handler = handler
    resp = await _call(_session(), "POST", json={"username": "kuai", "password": PASSWORD})
    assert resp.status_code == 502
    assert PASSWORD not in resp.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        {"password": PASSWORD},  # 少帳號：FastAPI 預設的 422 會把整個 body 回顯
        {"username": ["kuai"], "password": PASSWORD},
        {"username": "kuai", "password": [PASSWORD]},
        [PASSWORD],
    ],
)
async def test_post_link_malformed_body_never_echoes_password(store, erp, body):
    erp.handler = lambda request: pytest.fail("格式錯誤不該打 ct-erp")
    resp = await _call(_session(), "POST", json=body)
    assert resp.status_code == 400
    assert PASSWORD not in resp.text


@pytest.mark.asyncio
async def test_post_link_non_json_body(store, erp):
    erp.handler = lambda request: pytest.fail("格式錯誤不該打 ct-erp")
    resp = await _call(
        _session(), "POST", content=f"password={PASSWORD}", headers={"content-type": "text/plain"}
    )
    assert resp.status_code == 400
    assert PASSWORD not in resp.text


@pytest.mark.asyncio
async def test_post_link_rejects_api_token_session(store, erp):
    """綁定只在 CTOS 網頁做：長效 API token（PAT）不能綁"""
    erp.handler = lambda request: pytest.fail("PAT 不該能綁定")
    resp = await _call(
        _session(auth_type="pat"), "POST", json={"username": "kuai", "password": PASSWORD}
    )
    assert resp.status_code == 403
    assert PASSWORD not in resp.text


@pytest.mark.asyncio
async def test_session_without_user_id_is_rejected(store, erp):
    erp.handler = lambda request: pytest.fail("沒有使用者 ID 不該打 ct-erp")
    for method, kwargs in (
        ("GET", {}),
        ("POST", {"json": {"username": "kuai", "password": PASSWORD}}),
        ("DELETE", {}),
    ):
        resp = await _call(_session(user_id=None), method, **kwargs)
        assert resp.status_code == 403, method


@pytest.mark.asyncio
async def test_delete_unlinks(store, erp):
    _linked(store)
    erp.handler = lambda request: httpx.Response(200, json={"ok": True, "revoked": 1})
    resp = await _call(_session(), "DELETE")
    assert resp.status_code == 200
    assert resp.json() == {"linked": False, "unlinked": True}
    assert 7 not in store.rows
    assert erp.calls[0].method == "DELETE"


@pytest.mark.asyncio
async def test_delete_when_erp_down_still_unlinks(store, erp):
    _linked(store)

    def handler(request):
        raise httpx.ConnectError("down", request=request)

    erp.handler = handler
    resp = await _call(_session(), "DELETE")
    assert resp.status_code == 200
    assert 7 not in store.rows


@pytest.mark.asyncio
async def test_delete_when_not_linked(store, erp):
    erp.handler = lambda request: pytest.fail("沒綁定不該打 ct-erp")
    resp = await _call(_session(), "DELETE")
    assert resp.status_code == 200
    assert resp.json() == {"linked": False, "unlinked": False}


@pytest.mark.asyncio
async def test_delete_rejects_api_token_session(store, erp):
    _linked(store)
    erp.handler = lambda request: pytest.fail("PAT 不該能解除")
    resp = await _call(_session(auth_type="pat"), "DELETE")
    assert resp.status_code == 403
    assert 7 in store.rows


def test_router_is_registered_in_module_registry():
    from ching_tech_os.modules import BUILTIN_MODULES

    assert BUILTIN_MODULES["ct-erp"]["routers"] == [{"module": ".api.ct_erp", "attr": "router"}]

