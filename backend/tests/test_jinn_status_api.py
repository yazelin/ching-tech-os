"""Jinn 工作狀態端點測試（GET /api/jinn-status）。

- app 權限：`jinn-status` 預設關閉；一般使用者沒開放 → 403，開放後 → 200，管理員一律放行。
- 讀檔：路徑來自 `settings.jinn_status_file`（測試改指到 tmp_path）。
  檔案不存在、不是 JSON 物件、超過 2 MB → 503 與中文說明。
- 過期判定：以 data.generatedAt（毫秒）算 ageSeconds，超過 300 秒 stale=True。
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import ching_tech_os.api.auth as auth_api
import ching_tech_os.api.jinn_status as jinn_status_api
from ching_tech_os.config import settings
from ching_tech_os.models.auth import SessionData
from ching_tech_os.services.permissions import DEFAULT_APP_PERMISSIONS


def _session(role: str = "user", app_permissions: dict[str, bool] | None = None) -> SessionData:
    now = datetime.now(timezone.utc)
    return SessionData(
        username="tester",
        password="xxx",
        nas_host="localhost",
        user_id=1,
        created_at=now,
        expires_at=now,
        role=role,
        app_permissions=app_permissions or {},
    )


def _app(session: SessionData) -> FastAPI:
    app = FastAPI()
    app.include_router(jinn_status_api.router)
    app.dependency_overrides[auth_api.get_current_session] = lambda: session
    return app


async def _get(app: FastAPI):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.get("/api/jinn-status")


def _snapshot(generated_at_ms: int | None = None) -> dict:
    if generated_at_ms is None:
        generated_at_ms = int(time.time() * 1000)
    return {
        "version": 1,
        "generatedAt": generated_at_ms,
        "attention": [],
        "now": {"working": [], "services": [], "timers": []},
        "tickets": [],
        "backlogs": [],
        "erp": None,
        "digest": None,
        "errors": [],
    }


@pytest.fixture
def status_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "status.json"
    monkeypatch.setattr(settings, "jinn_status_file", str(path))
    return path


GRANTED = {"jinn-status": True}


# ============================================================
# 權限
# ============================================================


def test_default_permission_is_closed() -> None:
    assert DEFAULT_APP_PERMISSIONS["jinn-status"] is False


@pytest.mark.asyncio
async def test_user_without_grant_denied(status_file: Path) -> None:
    status_file.write_text(json.dumps(_snapshot()), encoding="utf-8")
    resp = await _get(_app(_session(role="user")))
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_user_with_grant_ok(status_file: Path) -> None:
    snap = _snapshot()
    status_file.write_text(json.dumps(snap), encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"] == snap
    assert body["stale"] is False
    assert 0 <= body["ageSeconds"] < 60


@pytest.mark.asyncio
async def test_admin_allowed(status_file: Path) -> None:
    status_file.write_text(json.dumps(_snapshot()), encoding="utf-8")
    resp = await _get(_app(_session(role="admin")))
    assert resp.status_code == 200


# ============================================================
# 讀檔錯誤 → 503
# ============================================================


@pytest.mark.asyncio
async def test_missing_file_503(status_file: Path) -> None:
    assert not status_file.exists()
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 503
    detail = resp.json()["detail"]
    assert "Jinn" in detail
    assert "Traceback" not in detail


@pytest.mark.asyncio
async def test_bad_json_503(status_file: Path) -> None:
    status_file.write_text("{ 不是 json", encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 503
    assert "Traceback" not in resp.json()["detail"]


@pytest.mark.asyncio
async def test_json_not_object_503(status_file: Path) -> None:
    status_file.write_text("[1, 2, 3]", encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 503


@pytest.mark.asyncio
async def test_oversize_503(status_file: Path) -> None:
    snap = _snapshot()
    snap["digest"] = {"file": "x.md", "at": 0, "text": "a" * (2 * 1024 * 1024 + 10)}
    status_file.write_text(json.dumps(snap), encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 503
    assert "2 MB" in resp.json()["detail"]


# ============================================================
# 過期判定
# ============================================================


@pytest.mark.asyncio
async def test_stale_flag_when_older_than_300s(status_file: Path) -> None:
    old_ms = int((time.time() - 600) * 1000)
    status_file.write_text(json.dumps(_snapshot(old_ms)), encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 200
    body = resp.json()
    assert body["stale"] is True
    assert 590 <= body["ageSeconds"] <= 660


@pytest.mark.asyncio
async def test_not_stale_just_under_300s(status_file: Path) -> None:
    ms = int((time.time() - 240) * 1000)
    status_file.write_text(json.dumps(_snapshot(ms)), encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    body = resp.json()
    assert body["stale"] is False


@pytest.mark.asyncio
async def test_missing_generated_at_is_stale(status_file: Path) -> None:
    snap = _snapshot()
    del snap["generatedAt"]
    status_file.write_text(json.dumps(snap), encoding="utf-8")
    resp = await _get(_app(_session(role="user", app_permissions=GRANTED)))
    assert resp.status_code == 200
    body = resp.json()
    assert body["stale"] is True
    assert body["ageSeconds"] is None


def test_default_path_expands_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "jinn_status_file", "~/jinn/status/status.json")
    path = jinn_status_api.resolve_status_path()
    assert path == Path.home() / "jinn/status/status.json"
