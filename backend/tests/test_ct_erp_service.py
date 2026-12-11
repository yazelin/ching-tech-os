"""CTOS ↔ ct-erp 綁定與轉問（services/ct_erp.py）

規格：docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md 的「CTOS」一節。

ct-erp 一律用 `httpx.MockTransport` 假裝，不打真的 .6；資料庫用記憶體裡的假 store。
重點不是「打得通」，是規格「不能發生的事」：
- 密碼不進 log、不進例外訊息、不進回傳值、不進資料庫
- token 只存加密後的值
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from ching_tech_os.services import ct_erp
from ching_tech_os.utils.crypto import decrypt_credential, encrypt_credential

PASSWORD = "S3cret-pw-絕對不能外流"
TOKEN = "ctos_tok_abcdef0123456789"


# ============================================================
# 假 store（取代 ct_erp_links 資料表）
# ============================================================


class FakeStore:
    def __init__(self):
        self.rows: dict[int, dict] = {}

    async def fetch(self, user_id):
        row = self.rows.get(user_id)
        return dict(row) if row else None

    async def upsert(self, user_id, erp_username, erp_display_name, token_encrypted, expires_at):
        self.rows[user_id] = {
            "user_id": user_id,
            "erp_username": erp_username,
            "erp_display_name": erp_display_name,
            "token_encrypted": token_encrypted,
            "expires_at": expires_at,
            "erp_chat_id": None,
            "erp_chat_used_at": None,
            "linked_at": datetime.now(timezone.utc),
            "last_used_at": None,
        }

    async def delete(self, user_id, token_encrypted=None):
        row = self.rows.get(user_id)
        if row is None:
            return False
        if token_encrypted is not None and row["token_encrypted"] != token_encrypted:
            return False
        del self.rows[user_id]
        return True

    async def save_chat(self, user_id, chat_id):
        row = self.rows[user_id]
        now = datetime.now(timezone.utc)
        row["erp_chat_id"] = chat_id
        row["erp_chat_used_at"] = now
        row["last_used_at"] = now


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
    """裝一個假的 ct-erp；handler 由各測試指定，呼叫紀錄放在 calls。"""

    class Erp:
        handler = None
        calls: list[httpx.Request] = []

    def _dispatch(request: httpx.Request):
        Erp.calls.append(request)
        return Erp.handler(request)

    async def _adispatch(request: httpx.Request):
        Erp.calls.append(request)
        result = Erp.handler(request)
        if asyncio.iscoroutine(result):
            result = await result
        return result

    Erp.calls = []
    monkeypatch.setattr(ct_erp, "_transport", httpx.MockTransport(_adispatch))
    monkeypatch.setattr(ct_erp.settings, "ct_erp_url", "http://erp.test:8000")
    return Erp


def _linked(store: FakeStore, user_id: int = 7, *, chat_id=None, chat_used_at=None, expires_at=None):
    store.rows[user_id] = {
        "user_id": user_id,
        "erp_username": "kuai",
        "erp_display_name": "會計小美",
        "token_encrypted": encrypt_credential(TOKEN),
        "expires_at": expires_at or datetime.now(timezone.utc) + timedelta(days=300),
        "erp_chat_id": chat_id,
        "erp_chat_used_at": chat_used_at,
        "linked_at": datetime.now(timezone.utc),
        "last_used_at": None,
    }


def _sse(*events) -> bytes:
    body = ": keepalive\n\n"
    for ev in events:
        body += "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
    return body.encode("utf-8")


def _sse_response(*events) -> httpx.Response:
    return httpx.Response(200, content=_sse(*events), headers={"content-type": "text/event-stream"})


# ============================================================
# 綁定
# ============================================================


@pytest.mark.asyncio
async def test_link_success_stores_encrypted_token_and_drops_password(store, erp, caplog):
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/api/users/me/ctos-link"
        # 帳密只走 Basic 標頭，不放在網址或本文
        assert request.headers["authorization"].startswith("Basic ")
        assert PASSWORD not in str(request.url)
        assert PASSWORD.encode() not in request.content
        return httpx.Response(
            200,
            json={
                "token": TOKEN,
                "expires_at": "2027-12-11T08:00:00+00:00",
                "username": "kuai",
                "display_name": "會計小美",
            },
        )

    erp.handler = handler
    with caplog.at_level(logging.DEBUG):
        status = await ct_erp.link_account(7, "kuai", PASSWORD)

    assert status["linked"] is True
    assert status["erp_username"] == "kuai"
    assert status["erp_display_name"] == "會計小美"
    assert "token" not in status
    row = store.rows[7]
    assert row["token_encrypted"] != TOKEN
    assert decrypt_credential(row["token_encrypted"]) == TOKEN
    assert row["expires_at"] == datetime(2027, 12, 11, 8, 0, tzinfo=timezone.utc)
    # 密碼與 token 原文都不能出現在資料庫、回傳值、log
    assert PASSWORD not in json.dumps(row, default=str)
    assert PASSWORD not in json.dumps(status, default=str)
    assert TOKEN not in json.dumps(status, default=str)
    assert PASSWORD not in caplog.text
    assert TOKEN not in caplog.text


@pytest.mark.asyncio
async def test_link_wrong_password_raises_400_without_password(store, erp, caplog):
    erp.handler = lambda request: httpx.Response(401, json={"detail": "帳號或密碼錯誤"})
    with caplog.at_level(logging.DEBUG), pytest.raises(ct_erp.CtErpCredentialError) as exc:
        await ct_erp.link_account(7, "kuai", PASSWORD)
    assert exc.value.status_code == 400
    assert exc.value.message == "ct-erp 帳號或密碼錯誤"
    assert PASSWORD not in str(exc.value)
    assert PASSWORD not in repr(exc.value.args)
    assert PASSWORD not in caplog.text
    assert store.rows == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [404, 405])
async def test_link_old_ct_erp_404_or_405_raises_502(store, erp, status):
    """舊版 ct-erp：/api 下沒有這支回 404；它在 / 掛 StaticFiles，POST 也可能回 405"""
    erp.handler = lambda request: httpx.Response(status, json={"detail": "Not Found"})
    with pytest.raises(ct_erp.CtErpOutdatedError) as exc:
        await ct_erp.link_account(7, "kuai", PASSWORD)
    assert exc.value.status_code == 502
    assert exc.value.message == "ct-erp 還沒更新到支援綁定的版本"
    assert store.rows == {}


@pytest.mark.asyncio
async def test_link_ct_erp_unreachable_raises_502_without_password(store, erp, caplog):
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    erp.handler = handler
    with caplog.at_level(logging.DEBUG), pytest.raises(ct_erp.CtErpUnavailableError) as exc:
        await ct_erp.link_account(7, "kuai", PASSWORD)
    assert exc.value.status_code == 502
    assert PASSWORD not in str(exc.value)
    assert PASSWORD not in caplog.text
    # 例外鏈也不能把 httpx 的請求（帶 Basic 標頭）掛上去
    assert exc.value.__cause__ is None


@pytest.mark.asyncio
async def test_link_ct_erp_other_error_raises_502(store, erp):
    erp.handler = lambda request: httpx.Response(500, text="boom")
    with pytest.raises(ct_erp.CtErpUnavailableError):
        await ct_erp.link_account(7, "kuai", PASSWORD)


@pytest.mark.asyncio
async def test_link_ct_erp_bad_payload_raises_502(store, erp):
    erp.handler = lambda request: httpx.Response(200, json={"oops": True})
    with pytest.raises(ct_erp.CtErpUnavailableError):
        await ct_erp.link_account(7, "kuai", PASSWORD)
    assert store.rows == {}


@pytest.mark.asyncio
async def test_link_rejects_blank_input_without_calling_erp(store, erp):
    erp.handler = lambda request: pytest.fail("不該打 ct-erp")
    with pytest.raises(ct_erp.CtErpCredentialError):
        await ct_erp.link_account(7, "  ", PASSWORD)
    with pytest.raises(ct_erp.CtErpCredentialError):
        await ct_erp.link_account(7, "kuai", "")
    assert erp.calls == []


@pytest.mark.asyncio
async def test_relink_replaces_old_row_and_resets_chat(store, erp):
    _linked(store, chat_id=99, chat_used_at=datetime.now(timezone.utc))
    erp.handler = lambda request: httpx.Response(
        200,
        json={"token": "new-token", "expires_at": "2027-12-11T08:00:00+00:00",
              "username": "kuai", "display_name": "會計小美"},
    )
    await ct_erp.link_account(7, "kuai", PASSWORD)
    assert decrypt_credential(store.rows[7]["token_encrypted"]) == "new-token"
    assert store.rows[7]["erp_chat_id"] is None


@pytest.mark.asyncio
async def test_get_status_never_returns_token(store):
    assert await ct_erp.get_link_status(7) == {"linked": False}
    _linked(store)
    status = await ct_erp.get_link_status(7)
    assert status["linked"] is True
    assert status["erp_username"] == "kuai"
    assert status["erp_display_name"] == "會計小美"
    assert status["expires_at"]
    assert not [key for key in status if "token" in key]
    assert TOKEN not in json.dumps(status, default=str)


# ============================================================
# 解除綁定
# ============================================================


@pytest.mark.asyncio
async def test_unlink_revokes_on_erp_with_bearer_and_deletes_row(store, erp):
    _linked(store)

    def handler(request):
        assert request.method == "DELETE"
        assert request.url.path == "/api/users/me/ctos-link"
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        return httpx.Response(200, json={"ok": True, "revoked": 1})

    erp.handler = handler
    assert await ct_erp.unlink_account(7) is True
    assert 7 not in store.rows
    assert len(erp.calls) == 1


@pytest.mark.asyncio
async def test_unlink_still_deletes_locally_when_erp_fails(store, erp, caplog):
    _linked(store)

    def handler(request):
        raise httpx.ConnectError("down", request=request)

    erp.handler = handler
    with caplog.at_level(logging.WARNING):
        assert await ct_erp.unlink_account(7) is True
    assert 7 not in store.rows
    assert "ct-erp" in caplog.text
    assert TOKEN not in caplog.text


@pytest.mark.asyncio
async def test_unlink_still_deletes_locally_when_erp_returns_error(store, erp, caplog):
    _linked(store)
    erp.handler = lambda request: httpx.Response(401, json={"detail": "expired"})
    with caplog.at_level(logging.WARNING):
        assert await ct_erp.unlink_account(7) is True
    assert 7 not in store.rows
    assert "401" in caplog.text


@pytest.mark.asyncio
async def test_unlink_when_not_linked_returns_false(store, erp):
    erp.handler = lambda request: pytest.fail("沒綁定不該打 ct-erp")
    assert await ct_erp.unlink_account(7) is False


@pytest.mark.asyncio
async def test_unlink_with_undecryptable_token_deletes_locally(store, erp):
    _linked(store)
    store.rows[7]["token_encrypted"] = "not-a-valid-ciphertext"
    erp.handler = lambda request: pytest.fail("解不開 token 就不打 ct-erp")
    assert await ct_erp.unlink_account(7) is True
    assert 7 not in store.rows


# ============================================================
# 轉問小擎
# ============================================================


@pytest.mark.asyncio
async def test_ask_not_linked_returns_bind_instruction(store, erp):
    erp.handler = lambda request: pytest.fail("沒綁 ct-erp 不該打 ct-erp")
    result = await ct_erp.ask(7, "這個月採購單有幾張")
    assert result == ct_erp.NOT_LINKED_MESSAGE
    assert "系統設定" in result and "ct-erp 帳號" in result


@pytest.mark.asyncio
async def test_ask_success_new_chat_relays_text(store, erp):
    _linked(store)

    def handler(request):
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        if request.method == "POST" and request.url.path == "/api/jinn/chats":
            return httpx.Response(200, json={"id": 41})
        if request.method == "POST" and request.url.path == "/api/jinn/chats/41/messages":
            assert json.loads(request.content) == {"message": "這個月採購單有幾張"}
            return _sse_response(
                {"type": "accepted", "message_id": 5},
                {"type": "text", "text": "我先查一下。"},
                {"type": "reset"},
                {"type": "text", "text": "12/1 到 12/11，"},
                {"type": "text", "text": "採購單 7 張。"},
                {"type": "done", "tool_calls": []},
            )
        pytest.fail(f"意外的請求 {request.method} {request.url}")

    erp.handler = handler
    result = await ct_erp.ask(7, "這個月採購單有幾張")
    assert result.startswith(ct_erp.RESULT_PREFIX)
    assert "12/1 到 12/11，採購單 7 張。" in result
    # reset 之前的字不算答案
    assert "我先查一下" not in result
    assert store.rows[7]["erp_chat_id"] == 41
    assert store.rows[7]["last_used_at"] is not None


@pytest.mark.asyncio
async def test_ask_within_30_minutes_reuses_chat(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc) - timedelta(minutes=10))

    def handler(request):
        assert request.url.path == "/api/jinn/chats/41/messages", "30 分鐘內要沿用同一個對話"
        return _sse_response({"type": "text", "text": "還是 7 張。"}, {"type": "done"})

    erp.handler = handler
    result = await ct_erp.ask(7, "那上個月呢")
    assert "還是 7 張。" in result
    assert len(erp.calls) == 1


@pytest.mark.asyncio
async def test_ask_after_30_minutes_starts_new_chat(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc) - timedelta(minutes=31))

    def handler(request):
        if request.url.path == "/api/jinn/chats":
            return httpx.Response(200, json={"id": 42})
        assert request.url.path == "/api/jinn/chats/42/messages"
        return _sse_response({"type": "text", "text": "好。"}, {"type": "done"})

    erp.handler = handler
    await ct_erp.ask(7, "新問題")
    assert store.rows[7]["erp_chat_id"] == 42


@pytest.mark.asyncio
async def test_ask_reused_chat_gone_starts_new_chat(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))

    def handler(request):
        if request.url.path == "/api/jinn/chats/41/messages":
            return httpx.Response(404, json={"detail": "找不到這個對話"})
        if request.url.path == "/api/jinn/chats":
            return httpx.Response(200, json={"id": 43})
        assert request.url.path == "/api/jinn/chats/43/messages"
        return _sse_response({"type": "text", "text": "好。"}, {"type": "done"})

    erp.handler = handler
    result = await ct_erp.ask(7, "問題")
    assert "好。" in result
    assert store.rows[7]["erp_chat_id"] == 43


@pytest.mark.asyncio
async def test_ask_401_deletes_link_and_asks_to_relink(store, erp):
    _linked(store)
    erp.handler = lambda request: httpx.Response(401, json={"detail": "token 已失效"})
    result = await ct_erp.ask(7, "問題")
    assert result == ct_erp.RELINK_MESSAGE
    assert 7 not in store.rows


@pytest.mark.asyncio
async def test_ask_401_on_send_deletes_link(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    erp.handler = lambda request: httpx.Response(401, json={"detail": "token 已失效"})
    assert await ct_erp.ask(7, "問題") == ct_erp.RELINK_MESSAGE
    assert 7 not in store.rows


@pytest.mark.asyncio
async def test_ask_expired_link_asks_to_relink_without_calling(store, erp):
    _linked(store, expires_at=datetime.now(timezone.utc) - timedelta(days=1))
    erp.handler = lambda request: pytest.fail("過期就不打 ct-erp")
    assert await ct_erp.ask(7, "問題") == ct_erp.RELINK_MESSAGE
    assert 7 not in store.rows


@pytest.mark.asyncio
async def test_ask_undecryptable_token_keeps_link_and_tells_admin(store, erp, caplog):
    """解不開多半是 BOT_SECRET_KEY 換了：不刪綁定、請使用者通知管理員、記錯誤 log"""
    _linked(store)
    store.rows[7]["token_encrypted"] = "garbage"
    erp.handler = lambda request: pytest.fail("解不開就不打 ct-erp")
    with caplog.at_level(logging.ERROR, logger=ct_erp.logger.name):
        result = await ct_erp.ask(7, "問題")
    assert result == ct_erp.UNREADABLE_LINK_MESSAGE == "ct-erp 綁定讀不出來，請通知管理員。"
    assert 7 in store.rows
    assert any(r.levelno == logging.ERROR and "解不開" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_ask_401_does_not_delete_a_link_rebound_meanwhile(store, erp):
    """問到一半使用者重綁了：舊提問的 401 只刪舊 token 那一列，不刪新綁定"""
    _linked(store)
    new_encrypted = encrypt_credential("ctos_tok_NEW")

    def handler(request):
        # ct-erp 處理期間，使用者在網頁重綁成新 token
        store.rows[7]["token_encrypted"] = new_encrypted
        return httpx.Response(401, json={"detail": "token 已失效"})

    erp.handler = handler
    assert await ct_erp.ask(7, "問題") == ct_erp.RELINK_MESSAGE
    assert store.rows[7]["token_encrypted"] == new_encrypted


@pytest.mark.asyncio
async def test_expired_delete_is_conditional_on_token(store, erp, monkeypatch):
    """過期刪除也帶著這次讀到的 token_encrypted"""
    _linked(store, expires_at=datetime.now(timezone.utc) - timedelta(days=1))
    seen = []
    original = store.delete

    async def spy(user_id, token_encrypted=None):
        seen.append(token_encrypted)
        return await original(user_id, token_encrypted)

    monkeypatch.setattr(ct_erp, "_delete_link", spy)
    expected = store.rows[7]["token_encrypted"]
    assert await ct_erp.ask(7, "問題") == ct_erp.RELINK_MESSAGE
    assert seen == [expected]


@pytest.mark.asyncio
async def test_ask_timeout_returns_no_response_without_retry(store, erp, monkeypatch):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    monkeypatch.setattr(ct_erp.settings, "ct_erp_ask_timeout_sec", 0.2)

    async def handler(request):
        await asyncio.sleep(5)
        return _sse_response({"type": "done"})

    erp.handler = handler
    result = await ct_erp.ask(7, "問題")
    assert result == ct_erp.NO_RESPONSE_MESSAGE
    assert len(erp.calls) == 1, "逾時不重試"
    assert 7 in store.rows, "逾時不是綁定失效，不刪綁定"


@pytest.mark.asyncio
async def test_ask_stream_stalls_counts_as_timeout(store, erp, monkeypatch):
    """SSE 一直只送 keepalive、等不到 done：整體時間到就收手"""
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    monkeypatch.setattr(ct_erp.settings, "ct_erp_ask_timeout_sec", 0.3)

    class Stalling(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"type": "text", "text": "\xe6\x9f\xa5"}\n\n'
            while True:
                await asyncio.sleep(0.05)
                yield b": keepalive\n\n"

    erp.handler = lambda request: httpx.Response(
        200, stream=Stalling(), headers={"content-type": "text/event-stream"}
    )
    assert await ct_erp.ask(7, "問題") == ct_erp.NO_RESPONSE_MESSAGE


@pytest.mark.asyncio
async def test_ask_connect_error_returns_no_response(store, erp):
    _linked(store)

    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    erp.handler = handler
    assert await ct_erp.ask(7, "問題") == ct_erp.NO_RESPONSE_MESSAGE
    assert len(erp.calls) == 1
    assert 7 in store.rows


@pytest.mark.asyncio
async def test_ask_stream_ends_without_done_returns_no_response(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    erp.handler = lambda request: _sse_response({"type": "text", "text": "半句"})
    assert await ct_erp.ask(7, "問題") == ct_erp.NO_RESPONSE_MESSAGE


@pytest.mark.asyncio
async def test_ask_error_event_is_relayed(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    erp.handler = lambda request: _sse_response(
        {"type": "text", "text": "查到一半"},
        {"type": "error", "message": "查詢工具出錯"},
    )
    result = await ct_erp.ask(7, "問題")
    assert "查詢工具出錯" in result
    assert "查到一半" not in result
    assert not result.startswith(ct_erp.RESULT_PREFIX)


@pytest.mark.asyncio
async def test_ask_other_http_error_returns_no_response(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    erp.handler = lambda request: httpx.Response(500, text="boom")
    result = await ct_erp.ask(7, "問題")
    assert result.startswith(ct_erp.NO_RESPONSE_MESSAGE)
    assert 7 in store.rows


@pytest.mark.asyncio
async def test_ask_empty_answer(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    erp.handler = lambda request: _sse_response({"type": "done"})
    result = await ct_erp.ask(7, "問題")
    assert "沒有回覆內容" in result


@pytest.mark.asyncio
async def test_ask_truncates_question_to_erp_limit(store, erp):
    _linked(store, chat_id=41, chat_used_at=datetime.now(timezone.utc))
    seen = {}

    def handler(request):
        seen["message"] = json.loads(request.content)["message"]
        return _sse_response({"type": "text", "text": "好"}, {"type": "done"})

    erp.handler = handler
    await ct_erp.ask(7, "問" * 5000)
    assert len(seen["message"]) == ct_erp.MAX_QUESTION_CHARS


@pytest.mark.asyncio
async def test_ask_blank_question(store, erp):
    _linked(store)
    erp.handler = lambda request: pytest.fail("空問題不打 ct-erp")
    assert "問題" in await ct_erp.ask(7, "   ")


def test_parse_sse_ignores_comments_and_bad_json():
    lines = [": keepalive", "", "data: not-json", 'data: {"type": "text", "text": "a"}', "event: x"]
    assert list(ct_erp.parse_sse_lines(lines)) == [{"type": "text", "text": "a"}]


# ============================================================
# 資料表存取（假連線，只看 SQL 與參數）
# ============================================================


class _FakeConn:
    def __init__(self, row=None, status="DELETE 1"):
        self.row = row
        self.status = status
        self.calls: list[tuple[str, tuple]] = []

    async def fetchrow(self, sql, *args):
        self.calls.append((sql, args))
        return self.row

    async def execute(self, sql, *args):
        self.calls.append((sql, args))
        return self.status


@pytest.fixture
def fake_db(monkeypatch):
    from contextlib import asynccontextmanager

    holder = {"conn": _FakeConn()}

    @asynccontextmanager
    async def _conn():
        yield holder["conn"]

    monkeypatch.setattr(ct_erp, "get_connection", _conn)
    return holder


@pytest.mark.asyncio
async def test_store_functions_use_parameterised_sql(fake_db):
    fake_db["conn"] = _FakeConn(row={"user_id": 7, "erp_username": "kuai"})
    assert (await ct_erp._fetch_link(7))["erp_username"] == "kuai"

    fake_db["conn"] = _FakeConn(row=None)
    assert await ct_erp._fetch_link(8) is None

    conn = fake_db["conn"] = _FakeConn()
    expires = datetime(2027, 1, 1, tzinfo=timezone.utc)
    await ct_erp._upsert_link(7, "kuai", "會計小美", "enc", expires)
    sql, args = conn.calls[0]
    assert "INSERT INTO ct_erp_links" in sql and "ON CONFLICT (user_id)" in sql
    assert "erp_chat_id = NULL" in sql
    assert args == (7, "kuai", "會計小美", "enc", expires)

    conn = fake_db["conn"] = _FakeConn(status="DELETE 1")
    assert await ct_erp._delete_link(7) is True
    sql, args = conn.calls[0]
    assert "token_encrypted" not in sql and args == (7,)
    conn = fake_db["conn"] = _FakeConn(status="DELETE 0")
    assert await ct_erp._delete_link(7) is False
    conn = fake_db["conn"] = _FakeConn(status="DELETE 0")
    assert await ct_erp._delete_link(7, "enc-old") is False
    sql, args = conn.calls[0]
    assert "AND token_encrypted = $2" in sql and args == (7, "enc-old")

    conn = fake_db["conn"] = _FakeConn(status="UPDATE 1")
    await ct_erp._save_chat(7, 41)
    sql, args = conn.calls[0]
    assert "UPDATE ct_erp_links" in sql and args == (7, 41)
