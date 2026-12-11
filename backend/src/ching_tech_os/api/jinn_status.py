"""Jinn 工作狀態 API。

讀 jinn-agent `host/status-feed.mjs` 每分鐘寫出的快照 JSON（路徑見設定
`JINN_STATUS_FILE`），原樣回給前端「Jinn 工作狀態」app。資料格式由 jinn-agent
那邊定義，這裡只檢查「是 JSON 物件、不超過 2 MB」，並依 generatedAt 算出資料多舊。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..config import settings
from ..models.auth import SessionData
from ..services.permissions import require_app_permission

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/jinn-status", tags=["jinn-status"])

APP_ID = "jinn-status"
# 檔案上限：jinn-agent 寫出時已控制在 1 MB 內，這裡留一倍餘裕
MAX_FILE_BYTES = 2 * 1024 * 1024
# 超過這個秒數視為過期（timer 每分鐘寫一次，五分鐘沒更新就該提醒）
STALE_AFTER_SECONDS = 300


class JinnStatusUnavailable(Exception):
    """快照讀不到或內容不合格，訊息直接給使用者看。"""


def resolve_status_path() -> Path:
    """取得快照檔路徑（展開 ~）。"""
    return Path(settings.jinn_status_file).expanduser()


def _read_snapshot(path: Path) -> dict[str, Any]:
    """同步讀檔與解析；在 worker thread 執行，不卡 event loop。"""
    try:
        size = path.stat().st_size
    except FileNotFoundError as exc:
        raise JinnStatusUnavailable("找不到 Jinn 狀態檔，Jinn 主機程式可能還沒開始寫") from exc
    except OSError as exc:
        raise JinnStatusUnavailable("讀不到 Jinn 狀態檔") from exc

    if size > MAX_FILE_BYTES:
        raise JinnStatusUnavailable("Jinn 狀態檔超過 2 MB，不讀取")

    try:
        with path.open("rb") as fh:
            raw = fh.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise JinnStatusUnavailable("讀不到 Jinn 狀態檔") from exc
    # 讀檔期間被換成更大的檔案時再擋一次
    if len(raw) > MAX_FILE_BYTES:
        raise JinnStatusUnavailable("Jinn 狀態檔超過 2 MB，不讀取")

    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JinnStatusUnavailable("Jinn 狀態檔不是合法的 JSON") from exc

    if not isinstance(data, dict):
        raise JinnStatusUnavailable("Jinn 狀態檔格式不對（不是 JSON 物件）")
    return data


def _age_seconds(data: dict[str, Any]) -> int | None:
    """依 generatedAt（毫秒）算資料多舊；沒有或格式不對回 None。"""
    generated_at = data.get("generatedAt")
    if isinstance(generated_at, bool) or not isinstance(generated_at, (int, float)):
        return None
    return max(0, int(time.time() - generated_at / 1000))


@router.get("")
async def get_jinn_status(
    session: SessionData = Depends(require_app_permission(APP_ID)),
) -> dict[str, Any]:
    """取得 Jinn 工作狀態快照。"""
    path = resolve_status_path()
    try:
        data = await asyncio.to_thread(_read_snapshot, path)
    except JinnStatusUnavailable as exc:
        logger.warning("Jinn 狀態讀取失敗：%s（%s）", exc, path)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from None

    age = _age_seconds(data)
    return {
        "data": data,
        "ageSeconds": age,
        "stale": age is None or age > STALE_AFTER_SECONDS,
    }
