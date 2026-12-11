"""ct-erp 帳號綁定 API（系統設定 app 的「ct-erp 帳號」區塊）

- GET    /api/ct-erp/link：有沒有綁、綁的 ct-erp 帳號與到期日（不回 token）
- POST   /api/ct-erp/link {username, password}：拿帳密換 ct-erp 的 ctos token，密碼用完就丟
- DELETE /api/ct-erp/link：請 ct-erp 撤銷並刪本地綁定

只能動自己的：user_id 一律取自登入 session，請求內容裡沒有 user_id 可以填。
綁定、解除只收網頁登入（auth_type=session），長效 API token 不行（規格：綁定只在 CTOS 網頁做）。

POST 刻意不用 Pydantic model 收：欄位缺漏或型別不對時，FastAPI 預設的 422 會把
整個 request body（含密碼）原樣回顯在回應裡。這裡自己解析，錯了只回固定訊息。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..models.auth import SessionData
from ..services import ct_erp
from .auth import get_current_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ct-erp", tags=["ct-erp"])

_BAD_REQUEST_MESSAGE = "請輸入 ct-erp 帳號和密碼"
# 帳密長度上限：只為了擋異常大的輸入，不回顯內容
_MAX_FIELD_CHARS = 256


def _require_user_id(session: SessionData) -> int:
    if session.user_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "找不到你的 CTOS 帳號")
    return session.user_id


def _require_web_login(session: SessionData) -> int:
    user_id = _require_user_id(session)
    if session.auth_type != "session":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "ct-erp 帳號只能在 CTOS 網頁綁定或解除")
    return user_id


@router.get("/link")
async def get_link(session: SessionData = Depends(get_current_session)) -> dict:
    user_id = _require_user_id(session)
    return await ct_erp.get_link_status(user_id)


@router.post("/link")
async def create_link(
    request: Request,
    session: SessionData = Depends(get_current_session),
) -> dict:
    user_id = _require_web_login(session)

    try:
        payload = await request.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, _BAD_REQUEST_MESSAGE)
    username = payload.get("username")
    password = payload.get("password")
    if (
        not isinstance(username, str)
        or not isinstance(password, str)
        or not username.strip()
        or not password
        or len(username) > _MAX_FIELD_CHARS
        or len(password) > _MAX_FIELD_CHARS
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, _BAD_REQUEST_MESSAGE)

    try:
        return await ct_erp.link_account(user_id, username, password)
    except ct_erp.CtErpError as exc:
        # message 是固定文字，不含帳密；不用 from exc，避免例外鏈被記錄時帶出細節
        raise HTTPException(exc.status_code, exc.message) from None


@router.delete("/link")
async def delete_link(session: SessionData = Depends(get_current_session)) -> dict:
    user_id = _require_web_login(session)
    unlinked = await ct_erp.unlink_account(user_id)
    return {"linked": False, "unlinked": unlinked}
