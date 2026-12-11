"""bot 改名小擎（Jinn）＋ERP／專案改問 ct-erp：程式碼提示詞與 migration 035

規格：docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md（CTOS 第 6～8 點）。

測試用的提示詞是自己組的「形狀相同的假提示詞」：開頭句、要換的段落原文、
中間夾其他段落。正式庫的內容不進 repo。
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ching_tech_os.services import linebot_agents
from ching_tech_os.services.permissions import DEPRECATED_TOOLS

BACKEND_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = BACKEND_ROOT / "migrations" / "versions" / "035_jinn_persona_and_ct_erp_prompts.py"

# ching-tech/brand docs/10-jinn-persona.md「她怎麼講話」「她不做的事」原文（照抄的依據）
BRAND_SPEAKING = [
    "- 短句。先講答案，再講依據：查了哪幾張單、哪個日期區間、用的是誰的權限。",
    "- 數字照查到的講，不估、不湊整數。查不到就說查不到，並說明查了哪裡。",
    "- 不確定就說不確定，然後問一個問題確認，不猜。",
    "- 不寒暄、不客套，結尾不加「還有什麼需要幫忙的嗎」。不用 emoji，不用驚嘆號。",
    "- 稱呼對方用 ct-erp 或 LINE 上的顯示名稱。",
]
BRAND_NOT_DOING = [
    "- 不憑印象回答帳務和庫存，一定先查。",
    "- 不做超出對方權限的事。她用的是對方的帳號，對方看不到的東西她也看不到。",
    "- 不把一個人能看的資料講給另一個人。",
    "- 會改到資料的動作，要先把內容複述一次，等對方確認才做。",
]

RETIRED_TOOLS = sorted(DEPRECATED_TOOLS)


def load_migration():
    spec = importlib.util.spec_from_file_location("migration_035", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def fake_personal(m) -> str:
    """形狀同正式庫 linebot-personal 的假提示詞（含後台手改過的 ERPNext 指引）"""
    s = m.SECTIONS
    return (
        "你是擎添工業的 AI 助理，透過 Line 或 Telegram 與用戶進行個人對話。\n\n"
        "你可以使用以下工具：\n\n"
        + s["personal_erp"][0]
        + "\n\n【NAS 共用檔案】\n- search_nas_files: 搜尋 NAS（假段落）\n\n"
        "【工具選擇指引（更新）】\n・知識 → search_knowledge\n"
        + s["personal_guide_erpnext"][0]
        + "\n・看板 → Asana\n\n"
        + s["personal_guide_erpnext_vs_asana"][0]
        + "\n・「看板」→ Asana\n使用工具的流程：\n"
        + s["personal_flow_project"][0]
        + "\n2. 查詢知識庫時，用 search_knowledge（假段落）\n"
        + s["personal_flow_erp"][0]
        + "\n\n回應原則（假段落）：\n- 使用繁體中文\n- 語氣親切專業\n"
        "\n格式規則（假段落）：\n- 只能使用純文字、emoji、全形標點符號\n- 列表用「・」\n"
        "【語音回覆】\n- text_to_speech（假段落）\n"
    )


def fake_group(m) -> str:
    return (
        "你是擎添工業的 AI 助理，在 Line 或 Telegram 群組中協助回答問題。\n\n"
        + m.SECTIONS["group_erp"][0]
        + "\n\n【NAS 檔案】\n- search_nas_files（假段落）\n\n回應原則：\n- 回覆簡潔\n"
        "\n格式規則：\n- 只能使用純文字、emoji、全形標點符號\n- 分隔用空行\n"
    )


def _mentions(text: str, tool: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(tool)}(?![A-Za-z0-9_])", text) is not None


# ============================================================
# 程式碼裡的提示詞
# ============================================================


CODE_PROMPTS = ["LINEBOT_PERSONAL_PROMPT", "LINEBOT_GROUP_PROMPT"]


@pytest.mark.parametrize("prompt_name", CODE_PROMPTS)
def test_code_prompt_opens_as_jinn(prompt_name):
    prompt = getattr(linebot_agents, prompt_name)
    assert prompt.startswith("你是小擎（英文名 Jinn），擎添工業的 AI 助理")
    assert "你是擎添工業的 AI 助理" not in prompt


@pytest.mark.parametrize("prompt_name", CODE_PROMPTS)
def test_code_prompt_has_persona_verbatim(prompt_name):
    prompt = getattr(linebot_agents, prompt_name)
    assert linebot_agents.JINN_PERSONA_PROMPT in prompt
    for line in BRAND_SPEAKING + BRAND_NOT_DOING:
        assert line in prompt


def test_persona_is_copied_verbatim_from_brand():
    persona = linebot_agents.JINN_PERSONA_PROMPT
    speaking = persona.split("她怎麼講話：\n", 1)[1].split("\n\n", 1)[0]
    not_doing = persona.split("她不做的事：\n", 1)[1]
    assert speaking.splitlines() == BRAND_SPEAKING
    assert not_doing.splitlines() == BRAND_NOT_DOING


@pytest.mark.parametrize("prompt_name", CODE_PROMPTS)
def test_code_prompt_has_no_retired_tools(prompt_name):
    prompt = getattr(linebot_agents, prompt_name)
    leftovers = [tool for tool in RETIRED_TOOLS if _mentions(prompt, tool)]
    assert leftovers == []


def test_personal_prompt_routes_erp_to_ask_ct_erp():
    # 群組版刻意不提工具名稱：群組裡不查，只請人私訊
    assert "ask_ct_erp" in linebot_agents.LINEBOT_PERSONAL_PROMPT


def test_code_prompt_group_says_private_only():
    assert "只在私訊回答" in linebot_agents.LINEBOT_GROUP_PROMPT
    assert "只在私訊回答" in linebot_agents.LINEBOT_PERSONAL_PROMPT


@pytest.mark.asyncio
async def test_seed_prompt_opens_as_jinn_with_persona(monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(linebot_agents, "generate_tools_prompt", AsyncMock(return_value="工具"))
    personal = await linebot_agents._build_seed_prompt(is_group=False)
    group = await linebot_agents._build_seed_prompt(is_group=True)
    assert personal.startswith("你是小擎（英文名 Jinn），擎添工業的 AI 助理。")
    assert group.startswith("你是小擎（英文名 Jinn），擎添工業的 AI 助理，在群組中協助回答問題。")
    for prompt in (personal, group):
        assert linebot_agents.JINN_PERSONA_PROMPT in prompt


# ============================================================
# migration 035：純函式
# ============================================================


def test_migration_revision_chain():
    m = load_migration()
    assert m.revision == "035"
    assert m.down_revision == "034"


def test_migration_persona_matches_code():
    m = load_migration()
    assert m.PERSONA == linebot_agents.JINN_PERSONA_PROMPT
    assert m.NEW_OPENING == linebot_agents.JINN_OPENING


def test_migration_new_sections_match_code_prompts():
    """migration 換上去的段落要和程式碼的種子逐字相同（只改一邊會紅）"""
    m = load_migration()
    prompts = {
        m.PERSONAL: linebot_agents.LINEBOT_PERSONAL_PROMPT,
        m.GROUP: linebot_agents.LINEBOT_GROUP_PROMPT,
    }
    for prompt_name, names in m.PROMPT_SECTIONS.items():
        for name in names:
            if name in m.OPTIONAL_SECTIONS:
                continue
            assert m.SECTIONS[name][1] in prompts[prompt_name], name


def test_migration_new_sections_have_no_retired_tools():
    m = load_migration()
    for name, (old, new) in m.SECTIONS.items():
        assert not [t for t in RETIRED_TOOLS if _mentions(new, t)], name
    joined_old = "\n".join(old for old, _ in m.SECTIONS.values())
    # 舊段落確實是指向空表工具的那些
    for tool in ("find_project", "find_party", "find_item", "create_purchase_order"):
        assert tool in joined_old


def test_rewrite_personal_fake_prompt():
    m = load_migration()
    original = fake_personal(m)
    result = m.rewrite_prompt(m.PERSONAL, original)

    assert result.startswith(
        "你是小擎（英文名 Jinn），擎添工業的 AI 助理，透過 Line 或 Telegram 與用戶進行個人對話。\n\n"
        + m.PERSONA
        + "\n\n你可以使用以下工具："
    )
    assert m.PERSONAL_ERP_SECTION in result
    assert "ERPNext" not in result
    assert not [t for t in RETIRED_TOOLS if _mentions(result, t)]
    # 其他段落原樣保留
    for kept in ("【NAS 共用檔案】", "2. 查詢知識庫時", "【語音回覆】", "・看板 → Asana"):
        assert kept in result


def test_rewrite_group_fake_prompt():
    m = load_migration()
    result = m.rewrite_prompt(m.GROUP, fake_group(m))
    assert result.startswith(
        "你是小擎（英文名 Jinn），擎添工業的 AI 助理，在 Line 或 Telegram 群組中協助回答問題。\n\n"
        + m.PERSONA
    )
    assert m.GROUP_ERP_SECTION in result
    assert not [t for t in RETIRED_TOOLS if _mentions(result, t)]
    assert "【NAS 檔案】" in result


def test_rewrite_is_idempotent():
    m = load_migration()
    once = m.rewrite_prompt(m.PERSONAL, fake_personal(m))
    assert m.rewrite_prompt(m.PERSONAL, once) == once


def test_opening_changed_by_admin_is_left_alone(caplog):
    """開頭被後台改過（不是原本那句）：不換開頭、不加人設，段落照換"""
    m = load_migration()
    content = "你是公司的客服。\n\n" + m.SECTIONS["group_erp"][0]
    with caplog.at_level("WARNING"):
        result = m.rewrite_prompt(m.GROUP, content)
    assert result.startswith("你是公司的客服。")
    assert m.PERSONA not in result
    assert m.GROUP_ERP_SECTION in result
    assert "開頭已被改過" in caplog.text


def test_missing_required_section_warns_optional_does_not(caplog):
    m = load_migration()
    with caplog.at_level("INFO"):
        m.rewrite_prompt(m.PERSONAL, "你是擎添工業的 AI 助理。")
    warnings = " ".join(r.getMessage() for r in caplog.records if r.levelname == "WARNING")
    infos = " ".join(r.getMessage() for r in caplog.records if r.levelname == "INFO")
    assert "personal_erp" in warnings
    assert "personal_guide_erpnext" not in warnings
    assert "personal_guide_erpnext" in infos


def test_single_line_prompt_gets_persona():
    m = load_migration()
    result, changed = m.add_persona("你是擎添工業的 AI 助理。")
    assert changed is True
    assert result == "你是小擎（英文名 Jinn），擎添工業的 AI 助理。\n\n" + m.PERSONA


# ============================================================
# migration 035：upgrade／downgrade 來回（假連線）
# ============================================================


class _Row:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _Result:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def fetchall(self):
        return self._rows

    def scalar(self):
        return self._scalar


class _FakeDb:
    """只認得這支 migration 會下的幾種語句"""

    def __init__(self, prompts: dict[str, str]):
        self.prompts = dict(prompts)
        self.ids = {name: f"id-{name}" for name in prompts}
        self.backup: dict[str, tuple[str, str]] | None = None

    # op.get_bind()
    def get_bind(self):
        return self

    def create_table(self, name, *columns, **kwargs):
        assert self.backup is None
        self.backup = {}

    def drop_table(self, name):
        self.backup = None

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split())
        params = params or {}
        if sql.startswith("SELECT id, name, content FROM ai_prompts"):
            return _Result([
                _Row(id=self.ids[n], name=n, content=c)
                for n, c in self.prompts.items()
                if n in params["names"]
            ])
        if sql.startswith("INSERT INTO ai_prompts_backup_035"):
            self.backup[params["name"]] = (params["content"], params["upgraded"])
            return _Result()
        if sql.startswith("UPDATE ai_prompts SET content = :content, updated_at = NOW() WHERE id"):
            name = next(n for n, i in self.ids.items() if i == params["id"])
            self.prompts[name] = params["content"]
            return _Result()
        if sql.startswith("SELECT name, content, upgraded_content FROM ai_prompts_backup_035"):
            return _Result([
                _Row(name=n, content=c, upgraded_content=u) for n, (c, u) in self.backup.items()
            ])
        if sql.startswith("SELECT content FROM ai_prompts WHERE name"):
            return _Result(scalar=self.prompts.get(params["name"]))
        if sql.startswith("UPDATE ai_prompts SET content = :content, updated_at = NOW() WHERE name"):
            self.prompts[params["name"]] = params["content"]
            return _Result()
        raise AssertionError(f"沒預期的 SQL：{sql}")


def _run(m, db, fn):
    original = m.op
    m.op = db
    try:
        getattr(m, fn)()
    finally:
        m.op = original


def test_upgrade_then_downgrade_restores_exactly():
    m = load_migration()
    original = {
        m.PERSONAL: fake_personal(m),
        m.GROUP: fake_group(m),
        "other-prompt": "別的提示詞，不能被動到",
    }
    db = _FakeDb(original)

    _run(m, db, "upgrade")
    assert db.prompts[m.PERSONAL] == m.rewrite_prompt(m.PERSONAL, original[m.PERSONAL])
    assert db.prompts[m.GROUP] == m.rewrite_prompt(m.GROUP, original[m.GROUP])
    assert db.prompts["other-prompt"] == original["other-prompt"]
    assert set(db.backup) == {m.PERSONAL, m.GROUP}

    _run(m, db, "downgrade")
    assert db.prompts == original
    assert db.backup is None


def test_downgrade_restores_even_if_edited_after_upgrade(caplog):
    m = load_migration()
    original = {m.GROUP: fake_group(m)}
    db = _FakeDb(original)
    _run(m, db, "upgrade")
    db.prompts[m.GROUP] += "\n後台手改的一行"
    with caplog.at_level("WARNING"):
        _run(m, db, "downgrade")
    assert db.prompts == original
    assert "被改過" in caplog.text


def test_upgrade_skips_missing_and_unchanged_rows(caplog):
    m = load_migration()
    already = m.rewrite_prompt(m.GROUP, fake_group(m))
    db = _FakeDb({m.GROUP: already})
    with caplog.at_level("INFO"):
        _run(m, db, "upgrade")
    assert db.prompts[m.GROUP] == already
    assert db.backup == {}
    assert "linebot-personal" in caplog.text  # 沒有這筆要記警告

    _run(m, db, "downgrade")
    assert db.prompts[m.GROUP] == already


def test_downgrade_when_prompt_row_was_deleted(caplog):
    m = load_migration()
    db = _FakeDb({m.GROUP: fake_group(m)})
    _run(m, db, "upgrade")
    del db.prompts[m.GROUP]
    with caplog.at_level("WARNING"):
        _run(m, db, "downgrade")
    assert "無法還原" in caplog.text


# ============================================================
# migration 034／035：真的 PostgreSQL 來回（有給測試庫才跑）
# ============================================================

TEST_DB_URL = os.environ.get("CTOS_MIGRATION_TEST_DB_URL")


@pytest.mark.skipif(not TEST_DB_URL, reason="需要 CTOS_MIGRATION_TEST_DB_URL 指向可隨意建表的測試庫")
def test_real_postgres_round_trip():
    """在獨立 schema 裡建最小的 users／ai_prompts，跑 034＋035 upgrade 再 downgrade。"""
    import sqlalchemy as sa
    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext

    spec = importlib.util.spec_from_file_location(
        "migration_034", BACKEND_ROOT / "migrations" / "versions" / "034_add_ct_erp_links.py"
    )
    m034 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m034)
    m035 = load_migration()

    original = {m035.PERSONAL: fake_personal(m035), m035.GROUP: fake_group(m035)}
    url = TEST_DB_URL
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    engine = sa.create_engine(url)
    schema = "migration_035_roundtrip"
    with engine.begin() as conn:
        conn.execute(sa.text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        conn.execute(sa.text(f"CREATE SCHEMA {schema}"))
        conn.execute(sa.text(f"SET search_path TO {schema}"))
        conn.execute(sa.text("CREATE TABLE users (id serial PRIMARY KEY)"))
        conn.execute(sa.text(
            "CREATE TABLE ai_prompts (id serial PRIMARY KEY, name text UNIQUE, content text,"
            " updated_at timestamptz)"
        ))
        for name, content in original.items():
            conn.execute(
                sa.text("INSERT INTO ai_prompts (name, content) VALUES (:n, :c)"),
                {"n": name, "c": content},
            )
        ops = Operations(MigrationContext.configure(conn))
        for module in (m034, m035):
            module.op = ops
        try:
            m034.upgrade()
            m035.upgrade()
            upgraded = dict(conn.execute(sa.text("SELECT name, content FROM ai_prompts")).fetchall())
            assert upgraded[m035.PERSONAL].startswith(m035.NEW_OPENING)
            for content in upgraded.values():
                assert "純文字、emoji" not in content
            assert "語氣平穩直接" in upgraded[m035.PERSONAL]
            backups = conn.execute(sa.text(f"SELECT count(*) FROM {m035.BACKUP_TABLE}")).scalar()
            assert backups == 2
            conn.execute(sa.text("INSERT INTO users DEFAULT VALUES"))
            conn.execute(sa.text(
                "INSERT INTO ct_erp_links (user_id, erp_username, erp_display_name, token_encrypted)"
                " VALUES (1, 'kuai', '會計小美', 'enc')"
            ))
            conn.execute(sa.text("DELETE FROM users WHERE id = 1"))
            assert conn.execute(sa.text("SELECT count(*) FROM ct_erp_links")).scalar() == 0
            m035.downgrade()
            m034.downgrade()
            restored = dict(conn.execute(sa.text("SELECT name, content FROM ai_prompts")).fetchall())
            assert restored == original
        finally:
            conn.execute(sa.text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))


# ============================================================
# 觸發名稱
# ============================================================


def test_default_trigger_names_include_jinn():
    """群組裡叫「Jinn」「小擎」也會回（BOT_TRIGGER_NAMES 沒設時的預設值）"""
    env = {k: v for k, v in os.environ.items() if k != "BOT_TRIGGER_NAMES"}
    env["PYTHONIOENCODING"] = "utf-8"
    out = subprocess.run(
        [sys.executable, "-c",
         "import json;from ching_tech_os.config import settings;"
         "print(json.dumps(settings.line_bot_trigger_names, ensure_ascii=False))"],
        capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(BACKEND_ROOT), timeout=120,
    )
    assert out.returncode == 0, out.stderr
    names = __import__("json").loads(out.stdout.strip().splitlines()[-1])
    for name in ("ChingTech", "擎添", "Jinn", "小擎"):
        assert name in names
    # 比對不分大小寫，不重複列小寫的 jinn
    assert "jinn" not in names
    assert len({n.lower() for n in names}) == len(names)


def test_trigger_matches_jinn_mentions(monkeypatch):
    from ching_tech_os.config import settings
    from ching_tech_os.services.bot_line.trigger import should_trigger_ai

    monkeypatch.setattr(settings, "line_bot_trigger_names", ["擎添", "Jinn", "小擎"])
    assert should_trigger_ai("@小擎 這個月採購單有幾張", is_group=True)
    assert should_trigger_ai("@Jinn 幫我查", is_group=True)
    assert should_trigger_ai("@jinn 幫我查", is_group=True)
    assert not should_trigger_ai("小擎今天好像很忙", is_group=True)



# ============================================================
# 人設與舊格式規則的矛盾（emoji、語氣）
# ============================================================

OLD_EMOJI_LINE = "- 只能使用純文字、emoji、全形標點符號"
NEW_FORMAT_LINE = "- 只能使用純文字、全形標點符號"


@pytest.mark.parametrize("prompt_name", CODE_PROMPTS)
def test_code_prompt_format_rule_has_no_emoji(prompt_name):
    prompt = getattr(linebot_agents, prompt_name)
    assert OLD_EMOJI_LINE not in prompt
    assert NEW_FORMAT_LINE in prompt
    assert "語氣親切專業" not in prompt


def test_code_personal_prompt_tone_is_calm_and_direct():
    assert "\n- 語氣平穩直接\n" in linebot_agents.LINEBOT_PERSONAL_PROMPT


@pytest.mark.asyncio
async def test_seed_prompt_tone_is_calm_and_direct(monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(linebot_agents, "generate_tools_prompt", AsyncMock(return_value="工具"))
    for is_group in (False, True):
        prompt = await linebot_agents._build_seed_prompt(is_group=is_group)
        assert "語氣平穩直接" in prompt
        assert "親切專業" not in prompt
        assert "emoji、" not in prompt


def test_rewrite_fixes_emoji_and_tone_lines():
    m = load_migration()
    personal = m.rewrite_prompt(m.PERSONAL, fake_personal(m))
    group = m.rewrite_prompt(m.GROUP, fake_group(m))
    for result in (personal, group):
        assert OLD_EMOJI_LINE not in result
        assert "\n" + NEW_FORMAT_LINE + "\n" in result
    assert "\n- 語氣平穩直接\n" in personal
    assert "語氣親切專業" not in personal
    # 旁邊的行不動
    assert "\n- 列表用「・」\n" in personal
    assert "\n- 分隔用空行\n" in group


def test_rewrite_leaves_edited_emoji_and_tone_lines_alone():
    """那一行被後台改過（多了字）就不吻合，不動"""
    m = load_migration()
    edited = (
        fake_personal(m)
        .replace(OLD_EMOJI_LINE + "\n", OLD_EMOJI_LINE + "，可以用貼圖\n")
        .replace("- 語氣親切專業\n", "- 語氣親切專業，多用敬語\n")
    )
    result = m.rewrite_prompt(m.PERSONAL, edited)
    assert OLD_EMOJI_LINE + "，可以用貼圖\n" in result
    assert "- 語氣親切專業，多用敬語\n" in result
