"""ct-erp 轉問工具：ask_ct_erp

往來對象、物料、庫存、採購、銷貨、傳票、收付款、專案管理的資料以 ct-erp（.6）
為準，CTOS 不另存一份。這支工具把使用者的問題轉給 ct-erp 的小擎，用提問者
本人在 ct-erp 的權限回答（規格：docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md）。

身分規則比其他工具嚴：
- 只認伺服器注入的 `CTOS_USER_ID`。`resolve_ctos_user_id()` 在沒有注入時會退回
  模型參數，這裡不退——不然未綁定的人叫模型帶 `ctos_user_id=1`，就能用 1 號
  使用者綁的 ct-erp 權限查帳（規格「A 綁的 ct-erp 權限被 B 用到」）。
- 群組一律不答：群組裡的人看得到回答，那是提問者一個人的權限。
- 只有伺服器注入 `CTOS_CT_ERP_ALLOWED=1` 的連線能用：bot 一對一私訊、網頁聊天。
  LINE 多人聊天室（room，沒有 group_id）、排程任務（會用建立者的 CTOS_USER_ID 跑，
  結果推到別處）都沒有這個旗標，一律拒絕。
"""

import os

from .. import ct_erp
from .server import (
    ensure_db_connection,
    is_ct_erp_allowed,
    logger,
    mcp,
    require_bound_user,
    resolve_bot_identity,
    resolve_bot_platform,
)

TOOL_NAME = "ask_ct_erp"

NOT_ALLOWED_MESSAGE = "ask_ct_erp 只在私訊小擎或 CTOS 網頁聊天裡能用（排程任務不能用）。"


def _injected_ctos_user_id() -> int | None:
    """伺服器注入的 CTOS 使用者；沒有注入就是 None（不看模型參數）。"""
    raw = os.environ.get("CTOS_USER_ID")
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        logger.warning("[ct-erp] CTOS_USER_ID 不是數字，當作未綁定")
        return None


@mcp.tool()
async def ask_ct_erp(question: str, ctos_user_id: int | None = None) -> str:
    """
    轉問 ct-erp 的小擎：往來對象（供應商／客戶）、物料、庫存、採購、銷貨、傳票、收付款、專案管理都用這支。
    用提問者本人在 ct-erp 的權限查，回傳內容照轉給使用者，數字與單號不要改。只在私訊回答。

    Args:
        question: 使用者的原話，補上必要的上下文（例如前面講到的廠商、月份）
        ctos_user_id: CTOS 用戶 ID（系統自動帶入，傳了也不會採用）
    """
    group_id, _platform_user_id = resolve_bot_identity(None, None)
    if group_id:
        return ct_erp.GROUP_DENIED_MESSAGE
    if not is_ct_erp_allowed():
        # bot 對話卻沒有旗標＝多人聊天室（LINE room）；其他（排程等）給通用說明
        if resolve_bot_platform():
            return ct_erp.GROUP_DENIED_MESSAGE
        return NOT_ALLOWED_MESSAGE

    uid = _injected_ctos_user_id()
    denied = require_bound_user(TOOL_NAME, uid)
    if denied:
        return denied

    await ensure_db_connection()
    return await ct_erp.ask(uid, question)
