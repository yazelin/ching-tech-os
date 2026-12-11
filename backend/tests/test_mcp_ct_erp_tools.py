"""MCP 工具 `ask_ct_erp`（services/mcp/ct_erp_tools.py）

身分只認伺服器注入（`CTOS_USER_ID`、`CTOS_BOT_*`），模型在參數裡宣稱的
ctos_user_id 一律不算數——不然未綁定的人在 LINE 叫模型帶 `ctos_user_id=1`，
就能拿 1 號使用者的 ct-erp 權限查帳。

分支（規格「驗收」）：群組、未綁 CTOS、未綁 ct-erp、已綁成功、401、逾時。
後四個的 ct-erp 行為在 test_ct_erp_service.py 用假 HTTP 驗過，這裡確認工具
把對的 user_id 交給 service、該擋的在打 ct-erp 之前就擋下來。
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from ching_tech_os.services import ct_erp
from ching_tech_os.services.mcp import ct_erp_tools
from ching_tech_os.services.permissions import (
    BOUND_USER_REQUIRED_MESSAGE,
    TOOL_APP_MAPPING,
    TOOLS_REQUIRE_BOUND_USER,
)

_IDENTITY_ENV = (
    "CTOS_USER_ID",
    "CTOS_BOT_GROUP_ID",
    "CTOS_GROUP_ID",
    "CTOS_BOT_USER_ID",
    "CTOS_BOT_PLATFORM",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in _IDENTITY_ENV:
        monkeypatch.delenv(key, raising=False)
    # 預設是允許的連線（bot 一對一私訊／網頁聊天）；不允許的情境各測試自己拿掉
    monkeypatch.setenv("CTOS_CT_ERP_ALLOWED", "1")
    monkeypatch.setattr(ct_erp_tools, "ensure_db_connection", AsyncMock())


@pytest.fixture
def ask(monkeypatch):
    mock = AsyncMock(return_value=f"{ct_erp.RESULT_PREFIX}\n\n採購單 7 張。")
    monkeypatch.setattr(ct_erp_tools.ct_erp, "ask", mock)
    return mock


@pytest.mark.asyncio
async def test_group_chat_is_refused_before_calling_erp(monkeypatch, ask):
    monkeypatch.setenv("CTOS_USER_ID", "7")
    monkeypatch.setenv("CTOS_BOT_GROUP_ID", "00000000-0000-0000-0000-000000000020")
    monkeypatch.setenv("CTOS_BOT_USER_ID", "U123")
    result = await ct_erp_tools.ask_ct_erp("這個月採購單有幾張")
    assert result == "ERP 的資料只在私訊回答，請私訊我。"
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_group_detected_by_legacy_group_env(monkeypatch, ask):
    monkeypatch.setenv("CTOS_USER_ID", "7")
    monkeypatch.setenv("CTOS_GROUP_ID", "00000000-0000-0000-0000-000000000020")
    assert await ct_erp_tools.ask_ct_erp("問題") == ct_erp.GROUP_DENIED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_unbound_ctos_user_gets_binding_message(monkeypatch, ask):
    monkeypatch.setenv("CTOS_BOT_USER_ID", "U123")
    result = await ct_erp_tools.ask_ct_erp("問題")
    assert result == BOUND_USER_REQUIRED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_model_supplied_ctos_user_id_is_ignored(monkeypatch, ask):
    """未綁定的人，模型帶別人的 ctos_user_id 也不能用別人的綁定"""
    monkeypatch.setenv("CTOS_BOT_USER_ID", "U-attacker")
    result = await ct_erp_tools.ask_ct_erp("問題", ctos_user_id=1)
    assert result == BOUND_USER_REQUIRED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_model_supplied_id_ignored_without_any_injection(ask):
    """沒有任何注入（不是 bot、也不是網頁聊天）：參數一樣不算數"""
    result = await ct_erp_tools.ask_ct_erp("問題", ctos_user_id=1)
    assert result == BOUND_USER_REQUIRED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_injected_user_wins_over_model_claim(monkeypatch, ask):
    monkeypatch.setenv("CTOS_USER_ID", "7")
    monkeypatch.setenv("CTOS_BOT_USER_ID", "U123")
    result = await ct_erp_tools.ask_ct_erp("這個月採購單有幾張", ctos_user_id=1)
    ask.assert_awaited_once_with(7, "這個月採購單有幾張")
    assert result.startswith(ct_erp.RESULT_PREFIX)


@pytest.mark.asyncio
async def test_web_chat_with_session_identity_is_allowed(monkeypatch, ask):
    """網頁聊天只注入 CTOS_USER_ID（沒有 bot 群組）：算本人私下問"""
    monkeypatch.setenv("CTOS_USER_ID", "7")
    await ct_erp_tools.ask_ct_erp("問題")
    ask.assert_awaited_once_with(7, "問題")


@pytest.mark.asyncio
async def test_bad_injected_user_id_counts_as_unbound(monkeypatch, ask):
    monkeypatch.setenv("CTOS_USER_ID", "not-a-number")
    assert await ct_erp_tools.ask_ct_erp("問題") == BOUND_USER_REQUIRED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_not_linked_relink_and_timeout_messages_pass_through(monkeypatch):
    monkeypatch.setenv("CTOS_USER_ID", "7")
    for message in (ct_erp.NOT_LINKED_MESSAGE, ct_erp.RELINK_MESSAGE, ct_erp.NO_RESPONSE_MESSAGE):
        monkeypatch.setattr(ct_erp_tools.ct_erp, "ask", AsyncMock(return_value=message))
        assert await ct_erp_tools.ask_ct_erp("問題") == message


@pytest.mark.asyncio
async def test_tool_is_registered_with_question_and_identity():
    from ching_tech_os.services.mcp.server import mcp

    tools = {tool.name: tool for tool in await mcp.list_tools()}
    assert "ask_ct_erp" in tools
    props = tools["ask_ct_erp"].inputSchema["properties"]
    assert "question" in props
    assert "ctos_user_id" in props


def test_permission_registries():
    # 不掛 app 權限（權限在 ct-erp 那邊，是本人的），但一定要綁 CTOS
    assert TOOL_APP_MAPPING["ask_ct_erp"] is None
    assert "ask_ct_erp" in TOOLS_REQUIRE_BOUND_USER


def test_module_registry_loads_ct_erp():
    from ching_tech_os.modules import BUILTIN_MODULES

    info = BUILTIN_MODULES["ct-erp"]
    assert info["mcp_module"] == ".services.mcp.ct_erp_tools"
    assert {"module": ".api.ct_erp", "attr": "router"} in info["routers"]


# ============================================================
# 空表的 ERP／專案工具對 AI 停用
# ============================================================


@pytest.mark.asyncio
async def test_bot_tool_list_has_ask_ct_erp_but_no_retired_tools():
    from ching_tech_os.services.mcp import erp_tools, project_tools  # noqa: F401 — 確保已註冊
    from ching_tech_os.services.mcp.server import get_mcp_tool_names
    from ching_tech_os.services.permissions import DEPRECATED_TOOLS

    names = await get_mcp_tool_names(exclude_group_only=True)
    assert "mcp__ching-tech-os__ask_ct_erp" in names
    leaked = [n for n in names if n.replace("mcp__ching-tech-os__", "") in DEPRECATED_TOOLS]
    assert leaked == []


def test_retired_tool_registry_covers_erp_and_project_tools():
    from ching_tech_os.services.permissions import (
        CT_ERP_RETIRED_TOOL_MESSAGE,
        DEPRECATED_TOOLS,
        is_tool_deprecated,
    )

    for name in ("find_project", "create_task", "find_party", "get_stock", "create_purchase_order"):
        assert DEPRECATED_TOOLS[name] == CT_ERP_RETIRED_TOOL_MESSAGE
    assert is_tool_deprecated("mcp__ching-tech-os__find_party") == (True, CT_ERP_RETIRED_TOOL_MESSAGE)
    # 其他工具不受影響
    assert is_tool_deprecated("search_knowledge") == (False, None)
    assert is_tool_deprecated("ask_ct_erp") == (False, None)
    from ching_tech_os.services.permissions import RETIRED_TOOL_APPS, TOOL_APP_MAPPING

    assert set(DEPRECATED_TOOLS) == {
        name for name, app in TOOL_APP_MAPPING.items() if app in RETIRED_TOOL_APPS
    }
    assert len(DEPRECATED_TOOLS) == 36  # 專案 9 支＋往來與物料 27 支


@pytest.mark.asyncio
async def test_retired_skills_not_loaded_from_any_root(tmp_path):
    """erp／project 就算被放進 external 目錄（external-first）也不載入；ct-erp 人人都有"""
    from ching_tech_os.skills import SkillManager

    external = tmp_path / "external"
    for name in ("erp", "project"):
        skill_dir = external / name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: 舊的\n---\n\n舊段落\n", encoding="utf-8"
        )
    sm = SkillManager(external_skills_dir=external)
    names = {s.name for s in await sm.get_skills_for_user({}, role="user")}
    assert "erp" not in names
    assert "project" not in names
    assert "ct-erp" in names
    admin_names = {s.name for s in await sm.get_skills_for_user({}, role="admin")}
    assert "erp" not in admin_names and "project" not in admin_names

    skill = await sm.get_skill("ct-erp")
    assert skill.allowed_tools == ["mcp__ching-tech-os__ask_ct_erp"]
    assert "ask_ct_erp" in skill.prompt



# ============================================================
# 允許旗標：只有 bot 一對一私訊、網頁聊天注入
# ============================================================


@pytest.mark.asyncio
async def test_scheduled_task_without_flag_is_refused(monkeypatch, ask):
    """排程任務會用建立者的 CTOS_USER_ID 跑，但沒有允許旗標：不能拿他的 ct-erp 權限查"""
    monkeypatch.delenv("CTOS_CT_ERP_ALLOWED")
    monkeypatch.setenv("CTOS_USER_ID", "7")
    result = await ct_erp_tools.ask_ct_erp("這個月採購單有幾張")
    assert result == ct_erp_tools.NOT_ALLOWED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
async def test_line_room_without_flag_gets_private_only_message(monkeypatch, ask):
    """LINE 多人聊天室沒有 group_id，但 bot 對話沒有旗標＝不是一對一：回請私訊"""
    monkeypatch.delenv("CTOS_CT_ERP_ALLOWED")
    monkeypatch.setenv("CTOS_USER_ID", "7")
    monkeypatch.setenv("CTOS_BOT_PLATFORM", "line")
    monkeypatch.setenv("CTOS_BOT_USER_ID", "U123")
    assert await ct_erp_tools.ask_ct_erp("問題") == ct_erp.GROUP_DENIED_MESSAGE
    ask.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["0", "true", ""])
async def test_flag_must_be_exactly_one(monkeypatch, ask, value):
    monkeypatch.setenv("CTOS_CT_ERP_ALLOWED", value)
    monkeypatch.setenv("CTOS_USER_ID", "7")
    assert await ct_erp_tools.ask_ct_erp("問題") == ct_erp_tools.NOT_ALLOWED_MESSAGE
    ask.assert_not_awaited()


def test_build_bot_mcp_env_sets_flag_only_for_private_chat():
    from ching_tech_os.services.mcp import server as mcp_server

    private = mcp_server.build_bot_mcp_env(line_user_id="U1", platform="line", private_chat=True)
    assert private["CTOS_CT_ERP_ALLOWED"] == "1"
    # 群組就算呼叫端誤傳 private_chat=True 也不注入
    group = mcp_server.build_bot_mcp_env(
        line_group_id="g-1", line_user_id="U1", platform="line", private_chat=True
    )
    assert "CTOS_CT_ERP_ALLOWED" not in group
    # 預設不注入（room、受限模式等沒講明的呼叫端）
    assert "CTOS_CT_ERP_ALLOWED" not in mcp_server.build_bot_mcp_env(line_user_id="U1", platform="line")
    assert mcp_server.ct_erp_allowed_env() == {"CTOS_CT_ERP_ALLOWED": "1"}
