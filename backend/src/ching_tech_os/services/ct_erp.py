"""CTOS ↔ ct-erp：帳號綁定與轉問 ct-erp 的小擎

規格：docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md 的「CTOS」一節。

做法是「每人一枚 ct-erp 發的長期 ctos token」：使用者在 CTOS 網頁輸入一次 ct-erp
帳密，CTOS 拿去換一枚 token（ct-erp 那邊只存雜湊、只准問小擎與撤銷自己），
CTOS 只存加密後的 token，密碼用完就丟。之後 LINE／Telegram 私訊問 ERP 的事，
`ask_ct_erp` 工具拿這枚 token 替本人問 ct-erp 的小擎，權限就是本人的。

不能發生的事（規格原文）：
- ct-erp 密碼被存起來、寫進 log、或出現在提示詞裡
  → 密碼只放進 httpx 的 Basic 標頭；例外一律 `from None`，不把帶標頭的請求掛進例外鏈；
    log 只記 user_id 與 ct-erp 帳號名稱。
- A 綁的權限被 B 用到 → 本模組只收呼叫端給的 user_id；身分怎麼來由
  `services/mcp/ct_erp_tools.py` 與 API 層負責（只認伺服器注入／session）。
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta, timezone

import httpx

from ..config import settings
from ..database import get_connection
from ..utils.crypto import decrypt_credential, encrypt_credential

logger = logging.getLogger(__name__)

# ============================================================
# 給使用者／模型看的訊息（規格逐字）
# ============================================================

NOT_LINKED_MESSAGE = (
    "你還沒綁 ct-erp 帳號：到 CTOS 的系統設定 →『ct-erp 帳號』輸入 ct-erp 的帳密綁一次。"
)
RELINK_MESSAGE = "ct-erp 的綁定失效了，請到 CTOS 系統設定重新綁定。"
NO_RESPONSE_MESSAGE = "ct-erp 的小擎現在沒回應"
GROUP_DENIED_MESSAGE = "ERP 的資料只在私訊回答，請私訊我。"
# token 解不開多半是伺服器的 BOT_SECRET_KEY 換了，使用者重綁也只是暫時解；要管理員處理
UNREADABLE_LINK_MESSAGE = "ct-erp 綁定讀不出來，請通知管理員。"
EMPTY_QUESTION_MESSAGE = "要問 ct-erp 的問題是空的，請把問題寫清楚再問一次。"
# 開頭標明來源，讓模型照轉不改數字
RESULT_PREFIX = "以下是 ct-erp 小擎查到的結果（數字、日期、單號照原樣轉給使用者，不要改、不要補）："
ERROR_PREFIX = "ct-erp 的小擎這次沒查成："
EMPTY_ANSWER_MESSAGE = "ct-erp 的小擎沒有回覆內容。"

CREDENTIAL_ERROR_MESSAGE = "ct-erp 帳號或密碼錯誤"
OUTDATED_ERROR_MESSAGE = "ct-erp 還沒更新到支援綁定的版本"
UNAVAILABLE_ERROR_MESSAGE = "連不上 ct-erp，請稍後再試"

# ct-erp `MessageIn.message` 的上限（routers/jinn.py）
MAX_QUESTION_CHARS = 4000
# 同一個人這段時間內續問，沿用同一個 ct-erp 對話（小擎記得前面講過的事）
CHAT_REUSE_WINDOW = timedelta(minutes=30)
# 綁定／解除這類一次性請求的逾時（秒）
LINK_TIMEOUT_SEC = 15.0

# 測試用：換成 httpx.MockTransport 就不會打真的 ct-erp
_transport: httpx.AsyncBaseTransport | None = None


# ============================================================
# 例外
# ============================================================


class CtErpError(Exception):
    """綁定流程的錯誤；`message` 直接給使用者看，不含帳密。"""

    status_code = 502

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class CtErpCredentialError(CtErpError):
    status_code = 400

    def __init__(self, message: str = CREDENTIAL_ERROR_MESSAGE):
        super().__init__(message)


class CtErpOutdatedError(CtErpError):
    status_code = 502

    def __init__(self, message: str = OUTDATED_ERROR_MESSAGE):
        super().__init__(message)


class CtErpUnavailableError(CtErpError):
    status_code = 502

    def __init__(self, message: str = UNAVAILABLE_ERROR_MESSAGE):
        super().__init__(message)


class _Unauthorized(Exception):
    """ct-erp 回 401：token 被撤銷或過期。"""


class _BadStatus(Exception):
    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(status_code)


class _Incomplete(Exception):
    """SSE 結束了卻沒等到 done／error。"""


# ============================================================
# 資料表 ct_erp_links（migration 034）
# ============================================================


async def _fetch_link(user_id: int) -> dict | None:
    async with get_connection() as conn:
        row = await conn.fetchrow(
            """
            SELECT user_id, erp_username, erp_display_name, token_encrypted, expires_at,
                   erp_chat_id, erp_chat_used_at, linked_at, last_used_at
            FROM ct_erp_links WHERE user_id = $1
            """,
            user_id,
        )
    return dict(row) if row else None


async def _upsert_link(
    user_id: int,
    erp_username: str,
    erp_display_name: str,
    token_encrypted: str,
    expires_at: datetime | None,
) -> None:
    """一人一列；重綁就整列換掉，續問的對話也重來。"""
    async with get_connection() as conn:
        await conn.execute(
            """
            INSERT INTO ct_erp_links
                (user_id, erp_username, erp_display_name, token_encrypted, expires_at, linked_at)
            VALUES ($1, $2, $3, $4, $5, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                erp_username = EXCLUDED.erp_username,
                erp_display_name = EXCLUDED.erp_display_name,
                token_encrypted = EXCLUDED.token_encrypted,
                expires_at = EXCLUDED.expires_at,
                linked_at = NOW(),
                erp_chat_id = NULL,
                erp_chat_used_at = NULL,
                last_used_at = NULL
            """,
            user_id,
            erp_username,
            erp_display_name,
            token_encrypted,
            expires_at,
        )


async def _delete_link(user_id: int, token_encrypted: str | None = None) -> bool:
    """刪綁定。給了 token_encrypted 就只刪「還是這一份 token」的那列——

    問 ct-erp 可能要好幾分鐘，期間使用者可能已經重綁；舊提問回 401 或發現過期時，
    不能把剛重綁的新綁定一起刪掉。
    """
    async with get_connection() as conn:
        if token_encrypted is None:
            status = await conn.execute("DELETE FROM ct_erp_links WHERE user_id = $1", user_id)
        else:
            status = await conn.execute(
                "DELETE FROM ct_erp_links WHERE user_id = $1 AND token_encrypted = $2",
                user_id,
                token_encrypted,
            )
    return status.split()[-1] != "0"


async def _save_chat(user_id: int, chat_id: int) -> None:
    async with get_connection() as conn:
        await conn.execute(
            """
            UPDATE ct_erp_links
            SET erp_chat_id = $2, erp_chat_used_at = NOW(), last_used_at = NOW()
            WHERE user_id = $1
            """,
            user_id,
            chat_id,
        )


# ============================================================
# 共用
# ============================================================


def _client(timeout: httpx.Timeout | float) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=settings.ct_erp_url.rstrip("/"),
        transport=_transport,
        timeout=timeout,
    )


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _parse_expires_at(raw) -> datetime | None:
    if not raw:
        return None
    try:
        return _aware(datetime.fromisoformat(str(raw).replace("Z", "+00:00")))
    except ValueError:
        return None


def _iso(value: datetime | None) -> str | None:
    value = _aware(value)
    return value.isoformat() if value else None


def _parse_sse_line(line: str) -> dict | None:
    if not line.startswith("data: "):
        return None
    try:
        event = json.loads(line[len("data: "):])
    except ValueError:
        return None
    return event if isinstance(event, dict) else None


def parse_sse_lines(lines: Iterable[str]) -> Iterator[dict]:
    """ct-erp 的 SSE 格式：每則 `data: {json}`，`:` 開頭是 keepalive。"""
    for line in lines:
        event = _parse_sse_line(line)
        if event is not None:
            yield event


# ============================================================
# 綁定
# ============================================================


async def get_link_status(user_id: int) -> dict:
    """給網頁看的綁定狀態；不回 token。"""
    row = await _fetch_link(user_id)
    if not row:
        return {"linked": False}
    return {
        "linked": True,
        "erp_username": row["erp_username"],
        "erp_display_name": row["erp_display_name"],
        "expires_at": _iso(row["expires_at"]),
        "linked_at": _iso(row["linked_at"]),
    }


async def link_account(user_id: int, username: str, password: str) -> dict:
    """拿 ct-erp 帳密換 ctos token 存起來；密碼只用這一次。"""
    username = (username or "").strip()
    if not username or not password:
        raise CtErpCredentialError("請輸入 ct-erp 帳號和密碼")

    try:
        async with _client(LINK_TIMEOUT_SEC) as client:
            resp = await client.post("/api/users/me/ctos-link", auth=(username, password))
    except httpx.HTTPError as exc:
        # 只記例外類別：httpx 的例外會帶著 request（Basic 標頭裡就是密碼）
        logger.warning("綁定 ct-erp 連線失敗（user_id=%s）：%s", user_id, type(exc).__name__)
        raise CtErpUnavailableError() from None

    if resp.status_code == 401:
        logger.info("綁定 ct-erp 帳密錯誤（user_id=%s, erp_username=%s）", user_id, username)
        raise CtErpCredentialError()
    if resp.status_code in (404, 405):
        # 舊版 ct-erp 沒有這支：/api 下的路徑回 404；它在 / 掛了 StaticFiles，
        # 沒有對應路由的 POST 也可能回 405
        raise CtErpOutdatedError()
    if resp.status_code != 200:
        logger.warning("綁定 ct-erp 回應 HTTP %s（user_id=%s）", resp.status_code, user_id)
        raise CtErpUnavailableError(f"ct-erp 回應異常（HTTP {resp.status_code}）")

    try:
        data = resp.json()
        token = data["token"]
        if not isinstance(token, str) or not token:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        logger.warning("綁定 ct-erp 回應格式不對（user_id=%s）", user_id)
        raise CtErpUnavailableError("ct-erp 回應格式不對") from None

    erp_username = str(data.get("username") or username)
    erp_display_name = str(data.get("display_name") or erp_username)
    await _upsert_link(
        user_id,
        erp_username,
        erp_display_name,
        encrypt_credential(token),
        _parse_expires_at(data.get("expires_at")),
    )
    logger.info("CTOS 使用者 %s 已綁定 ct-erp 帳號 %s", user_id, erp_username)
    return await get_link_status(user_id)


async def unlink_account(user_id: int) -> bool:
    """解除綁定：先請 ct-erp 撤銷 token（失敗只記警告），再刪本地那列。

    Returns:
        原本有沒有綁定
    """
    row = await _fetch_link(user_id)
    if not row:
        return False

    try:
        token = decrypt_credential(row["token_encrypted"])
    except ValueError:
        token = ""
        logger.warning("ct-erp token 解不開，只刪本地綁定（user_id=%s）", user_id)

    if token:
        try:
            async with _client(LINK_TIMEOUT_SEC) as client:
                resp = await client.delete(
                    "/api/users/me/ctos-link",
                    headers={"Authorization": f"Bearer {token}"},
                )
            if resp.status_code != 200:
                logger.warning(
                    "ct-erp 撤銷綁定回應 HTTP %s，照樣刪本地綁定（user_id=%s）",
                    resp.status_code,
                    user_id,
                )
        except httpx.HTTPError as exc:
            logger.warning(
                "ct-erp 撤銷綁定失敗（%s），照樣刪本地綁定（user_id=%s）",
                type(exc).__name__,
                user_id,
            )

    await _delete_link(user_id)
    logger.info("CTOS 使用者 %s 已解除 ct-erp 綁定", user_id)
    return True


# ============================================================
# 轉問小擎
# ============================================================


async def _create_chat(client: httpx.AsyncClient, headers: dict) -> int:
    resp = await client.post("/api/jinn/chats", headers=headers)
    if resp.status_code == 401:
        raise _Unauthorized()
    if resp.status_code != 200:
        raise _BadStatus(resp.status_code)
    try:
        return int(resp.json()["id"])
    except (ValueError, KeyError, TypeError):
        raise _BadStatus(resp.status_code) from None


_CHAT_GONE = object()


async def _send(client: httpx.AsyncClient, headers: dict, chat_id: int, question: str):
    """送出問題、讀 SSE 到 done／error，回傳給模型的文字；對話不見了回 _CHAT_GONE。"""
    async with client.stream(
        "POST",
        f"/api/jinn/chats/{chat_id}/messages",
        headers=headers,
        json={"message": question},
    ) as resp:
        if resp.status_code == 401:
            raise _Unauthorized()
        if resp.status_code == 404:
            return _CHAT_GONE
        if resp.status_code != 200:
            raise _BadStatus(resp.status_code)

        parts: list[str] = []
        async for line in resp.aiter_lines():
            event = _parse_sse_line(line)
            if event is None:
                continue
            kind = event.get("type")
            if kind == "text":
                parts.append(str(event.get("text") or ""))
            elif kind == "reset":
                # 跟 ct-erp 一致：查資料前講的話不是答案
                parts.clear()
            elif kind == "done":
                text = "".join(parts).strip()
                if not text:
                    return EMPTY_ANSWER_MESSAGE
                return f"{RESULT_PREFIX}\n\n{text}"
            elif kind == "error":
                message = str(event.get("message") or "沒有說明原因")
                return f"{ERROR_PREFIX}{message}"
    raise _Incomplete()


async def _ask_with_token(user_id: int, row: dict, token: str, question: str) -> str:
    headers = {"Authorization": f"Bearer {token}"}
    used_at = _aware(row.get("erp_chat_used_at"))
    chat_id = row.get("erp_chat_id")
    reused = bool(
        chat_id and used_at and datetime.now(timezone.utc) - used_at < CHAT_REUSE_WINDOW
    )
    if not reused:
        chat_id = None

    timeout = httpx.Timeout(float(settings.ct_erp_ask_timeout_sec) + 5, connect=10.0)
    async with _client(timeout) as client:
        if chat_id is None:
            chat_id = await _create_chat(client, headers)
        result = await _send(client, headers, chat_id, question)
        if result is _CHAT_GONE and reused:
            # 沿用的對話在 ct-erp 那邊不見了：開新的再問一次（不是重試同一個請求）
            chat_id = await _create_chat(client, headers)
            result = await _send(client, headers, chat_id, question)
        if result is _CHAT_GONE:
            raise _BadStatus(404)

    await _save_chat(user_id, chat_id)
    return result


async def ask(user_id: int, question: str) -> str:
    """用 user_id 綁的 ct-erp token 問小擎，回傳要交給模型的文字。

    呼叫端要先確認：user_id 是伺服器驗過的身分、而且不是在群組裡。
    """
    question = (question or "").strip()
    if not question:
        return EMPTY_QUESTION_MESSAGE

    row = await _fetch_link(user_id)
    if not row:
        return NOT_LINKED_MESSAGE

    token_encrypted = row["token_encrypted"]
    expires_at = _aware(row.get("expires_at"))
    if expires_at and expires_at <= datetime.now(timezone.utc):
        await _delete_link(user_id, token_encrypted)
        logger.info("ct-erp 綁定已過期，已刪除（user_id=%s）", user_id)
        return RELINK_MESSAGE

    try:
        token = decrypt_credential(token_encrypted)
    except ValueError:
        token = ""
    if not token:
        # 不刪綁定：多半是 BOT_SECRET_KEY 換了，刪掉只會讓所有人都要重綁、也蓋掉問題
        logger.error("ct-erp token 解不開，請檢查 BOT_SECRET_KEY（user_id=%s）", user_id)
        return UNREADABLE_LINK_MESSAGE

    question = question[:MAX_QUESTION_CHARS]
    try:
        return await asyncio.wait_for(
            _ask_with_token(user_id, row, token, question),
            timeout=float(settings.ct_erp_ask_timeout_sec),
        )
    except _Unauthorized:
        await _delete_link(user_id, token_encrypted)
        logger.info("ct-erp 回 401，已刪除失效的綁定（user_id=%s）", user_id)
        return RELINK_MESSAGE
    except asyncio.TimeoutError:
        logger.warning("ct-erp 小擎逾時（user_id=%s）", user_id)
        return NO_RESPONSE_MESSAGE
    except _BadStatus as exc:
        logger.warning("ct-erp 回應 HTTP %s（user_id=%s）", exc.status_code, user_id)
        return f"{NO_RESPONSE_MESSAGE}（HTTP {exc.status_code}）"
    except (httpx.HTTPError, _Incomplete) as exc:
        logger.warning("問 ct-erp 小擎失敗（%s，user_id=%s）", type(exc).__name__, user_id)
        return NO_RESPONSE_MESSAGE
