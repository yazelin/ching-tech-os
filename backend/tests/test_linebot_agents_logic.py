"""測試 LineBot Agent 管理邏輯

測試對象：linebot_agents.py 中的純函式
- generate_tools_prompt: 根據權限生成工具 prompt
- generate_usage_tips_prompt: 根據權限生成使用說明

用法：
    cd backend
    uv run pytest tests/test_linebot_agents_logic.py -v

"""

from pathlib import Path

import pytest

from ching_tech_os.services.linebot_agents import (
    generate_tools_prompt,
    generate_usage_tips_prompt,
    AGENT_LINEBOT_PERSONAL,
    AGENT_LINEBOT_GROUP,
)


class TestGenerateToolsPrompt:
    """測試根據權限動態生成工具 prompt"""

    @pytest.mark.asyncio
    async def test_no_permissions(self):
        """無任何權限時只有基礎工具"""
        prompt = await generate_tools_prompt({})
        # 應該包含基礎工具
        assert len(prompt) > 0
        # 不應包含專案管理工具
        assert "query_project" not in prompt

    @pytest.mark.asyncio
    async def test_project_management_permission(self):
        """專案問題由 ct-erp skill 接手，不再出現 ERPNext"""
        prompt = await generate_tools_prompt({"project-management": True})
        assert "ask_ct_erp" in prompt
        assert "erpnext" not in prompt.lower()

    @pytest.mark.asyncio
    async def test_knowledge_base_permission(self):
        """有知識庫權限"""
        prompt = await generate_tools_prompt({"knowledge-base": True})
        assert "search_knowledge" in prompt

    @pytest.mark.asyncio
    async def test_inventory_permission(self):
        """庫存問題由 ct-erp skill 接手，不再出現 ERPNext"""
        prompt = await generate_tools_prompt({"inventory-management": True})
        assert "ask_ct_erp" in prompt
        assert "erpnext" not in prompt.lower()

    @pytest.mark.asyncio
    async def test_file_manager_permission(self):
        """有檔案管理權限"""
        prompt = await generate_tools_prompt({"file-manager": True})
        assert "search_nas_files" in prompt

    @pytest.mark.asyncio
    async def test_multiple_permissions(self):
        """多個權限同時啟用"""
        perms = {
            "project-management": True,
            "knowledge-base": True,
            "inventory-management": True,
        }
        prompt = await generate_tools_prompt(perms)
        assert "ask_ct_erp" in prompt
        assert "search_knowledge" in prompt

    @pytest.mark.asyncio
    async def test_erp_questions_go_to_ct_erp(self):
        """2026-12-11 起 skills/erp 停用，ERP 問題由 ct-erp skill 的 ask_ct_erp 接手"""
        prompt = await generate_tools_prompt({"inventory-management": True})
        assert "ask_ct_erp" in prompt
        for tool in ("find_item", "get_stock", "create_purchase_order", "find_party"):
            assert tool not in prompt

    @pytest.mark.asyncio
    async def test_disabled_permission(self):
        """權限設為 False"""
        prompt = await generate_tools_prompt({"project-management": False})
        assert "query_project" not in prompt


class TestErpnextRemoved:
    """ERPNext 已停用：權限全開也不能再拿到它的說明、工具或 MCP server。

    2026-12-31 bot 被問品項價格時，仍照 extends/erpnext 的說明先查 ERPNext，
    失敗後才改問 ct-erp。
    """

    @pytest.mark.asyncio
    async def test_full_permissions_have_no_erpnext(self):
        from ching_tech_os.services.bot.agents import get_tools_for_user
        from ching_tech_os.services.permissions import get_full_permissions
        from ching_tech_os.skills import get_skill_manager

        apps = {**get_full_permissions()["apps"], "vendor-management": True}
        prompt = await generate_tools_prompt(apps)
        tools = await get_tools_for_user(apps, role="admin")
        servers = await get_skill_manager().get_required_mcp_servers(apps, role="admin")

        assert "erpnext" not in prompt.lower()
        assert [t for t in tools if "erpnext" in t.lower()] == []
        assert "erpnext" not in servers
        assert "ask_ct_erp" in prompt

    @pytest.mark.asyncio
    async def test_leftover_erpnext_folder_is_not_loaded(self, tmp_path, monkeypatch):
        """git pull 移除 submodule 後，部署機的資料夾會留著；留著也不能載入"""
        from ching_tech_os.config import settings
        from ching_tech_os.skills import SkillManager

        for name in ("inventory", "project-mgmt", "vendor"):
            skill_dir = tmp_path / "erpnext" / "skills" / name
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: x\n"
                "allowed-tools: mcp__erpnext__get_document\n---\n使用 ERPNext\n",
                encoding="utf-8",
            )
        monkeypatch.setattr(settings, "extends_dir", str(tmp_path))
        names = {s.name for s in await SkillManager().get_all_skills()}
        assert not names & {"inventory", "project-mgmt", "vendor"}
        assert "ct-erp" in names

    def test_extends_do_not_register_erpnext(self, monkeypatch):
        from ching_tech_os.services import claude_agent

        monkeypatch.setattr(claude_agent, "_extends_mcp_servers", None)
        assert "erpnext" not in claude_agent._load_extends_mcp_servers()

    def test_repo_has_no_erpnext_submodule(self):
        repo = Path(__file__).resolve().parents[2]
        assert "erpnext" not in (repo / ".gitmodules").read_text(encoding="utf-8")
        assert "erpnext" not in (repo / ".mcp.json.example").read_text(encoding="utf-8")


class TestGenerateUsageTipsPrompt:
    """測試使用說明 prompt 生成"""

    def test_no_permissions(self):
        """無權限時無提示"""
        tips = generate_usage_tips_prompt({})
        assert tips == ""

    def test_knowledge_tips(self):
        """知識庫使用提示"""
        tips = generate_usage_tips_prompt({"knowledge-base": True})
        assert "search_knowledge" in tips

    def test_erpnext_permissions_no_tips(self):
        """ERPNext 模組化後，project-management / inventory-management 不再產生 tips"""
        tips_project = generate_usage_tips_prompt({"project-management": True})
        tips_inventory = generate_usage_tips_prompt({"inventory-management": True})
        assert tips_project == ""
        assert tips_inventory == ""


class TestAgentConstants:
    """測試 Agent 名稱常數"""

    def test_personal_agent_name(self):
        # 值由 BOT_DEFAULT_PERSONAL_AGENT 環境變數決定，預設 linebot-personal
        assert isinstance(AGENT_LINEBOT_PERSONAL, str)
        assert len(AGENT_LINEBOT_PERSONAL) > 0

    def test_group_agent_name(self):
        # 值由 BOT_DEFAULT_GROUP_AGENT 環境變數決定，預設 linebot-group
        assert isinstance(AGENT_LINEBOT_GROUP, str)
        assert len(AGENT_LINEBOT_GROUP) > 0
