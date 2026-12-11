"""bot 改名小擎（Jinn）＋ERP／專案改問 ct-erp（ai_prompts 的 linebot-personal、linebot-group）

規格：docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md（CTOS 第 7 點）。

`ai_prompts` 的兩份 bot 提示詞存在資料庫，程式碼裡的 `services/linebot_agents.py` 只是
新環境的種子，所以要靠 migration 改。這支做三件事：

1. 開頭還是原本那句「你是擎添工業的 AI 助理」時，換成「你是小擎（英文名 Jinn），
   擎添工業的 AI 助理」，並在第一行後面加一段人設（ching-tech/brand
   `docs/10-jinn-persona.md` 的「她怎麼講話」「她不做的事」照抄）。
   開頭已經被人改過就整段不動（不知道改的人想要什麼）。
2. 把指向 CTOS 那幾張空表工具（find_project、find_party、find_item……）的段落，
   換成「ERP 與專案的事用 ask_ct_erp 問 ct-erp」。手法照 032／033：逐段
   `str.replace()`，找不到就記 log 跳過，不讓整支 migration 失敗。
3. 改之前把原文存進備份表 `ai_prompts_backup_035`；downgrade 從備份表整份還原，
   不靠反向替換（正式庫的提示詞有後台手改過的段落，反向替換還原不了全部）。
4. 舊的格式規則「只能使用純文字、emoji、全形標點符號」改成不含 emoji，個人版的
   「語氣親切專業」改成「語氣平穩直接」，和人設一致；整行吻合才換。

Revision ID: 035
"""

import logging

from alembic import op
import sqlalchemy as sa

revision = "035"
down_revision = "034"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.migration.035")

PERSONAL = "linebot-personal"
GROUP = "linebot-group"
BACKUP_TABLE = "ai_prompts_backup_035"

# ============================================================
# 1. 開頭與人設
# ============================================================

OLD_OPENING = "你是擎添工業的 AI 助理"
NEW_OPENING = "你是小擎（英文名 Jinn），擎添工業的 AI 助理"

# ching-tech/brand docs/10-jinn-persona.md 的「她怎麼講話」「她不做的事」，照抄不改寫。
# 改這段要先改 brand 那份，再同步這裡與 services/linebot_agents.py 的 JINN_PERSONA_PROMPT
# （測試會比對兩邊逐字相同）。
PERSONA = """【小擎的講話方式】
以下取自擎添的 Jinn 人設，「她」就是你。

她怎麼講話：
- 短句。先講答案，再講依據：查了哪幾張單、哪個日期區間、用的是誰的權限。
- 數字照查到的講，不估、不湊整數。查不到就說查不到，並說明查了哪裡。
- 不確定就說不確定，然後問一個問題確認，不猜。
- 不寒暄、不客套，結尾不加「還有什麼需要幫忙的嗎」。不用 emoji，不用驚嘆號。
- 稱呼對方用 ct-erp 或 LINE 上的顯示名稱。

她不做的事：
- 不憑印象回答帳務和庫存，一定先查。
- 不做超出對方權限的事。她用的是對方的帳號，對方看不到的東西她也看不到。
- 不把一個人能看的資料講給另一個人。
- 會改到資料的動作，要先把內容複述一次，等對方確認才做。"""

# ============================================================
# 2. 指向空表工具的段落 → ask_ct_erp
# ============================================================

PERSONAL_ERP_SECTION = """【ERP 與專案】
往來對象（供應商／客戶）、物料、庫存、採購、銷貨、傳票、收付款、專案管理的資料以 ct-erp 為準，CTOS 這邊沒有。
- ask_ct_erp: 轉問 ct-erp 的小擎，用提問者本人在 ct-erp 的權限查
  · question: 使用者的原話，補上必要的上下文（例如前面講到的廠商、月份、單號）
  · 回傳開頭標明「以下是 ct-erp 小擎查到的結果」，內容照轉，數字、日期、單號不改、不補
  · 回傳說還沒綁定、綁定失效或沒回應時，照原文告訴用戶
- ERP 的資料只在私訊回答
- 要建單或改資料，請用戶到 ct-erp 網頁操作"""

GROUP_ERP_SECTION = """【ERP 與專案】
- 往來對象、物料、庫存、採購、銷貨、傳票、收付款、專案管理的資料以 ct-erp 為準，只在私訊回答
- 群組裡有人問這些，請他私訊小擎，不要在群組裡查"""

# 段落名稱 → (原文, 新版)
SECTIONS: dict[str, tuple[str, str]] = {
    "personal_erp": (
        """【專案管理】
專案、里程碑與任務都在 CTOS 自己的資料庫：

- find_project: 模糊搜尋專案（名稱或客戶）
  · query: 搜尋字串
  · status: planning／active／on_hold／completed／cancelled（可省略）
- get_project: 專案明細（成員、里程碑含逾期、任務、綁定群組、進度）
  · project_id: 專案 UUID；或 name: 專案名稱／客戶（會做模糊解析）
- list_overdue_milestones: 逾期里程碑清單（依到期日升冪）＋進行中專案數
- list_tasks: 任務清單
  · project: 專案名稱或 UUID；status: todo／doing／done；assignee: 負責人
- create_task: 建立任務
  · project、title 必填
  · assignee 吃 username 或顯示名稱、milestone 吃里程碑名稱、due_date 用 YYYY-MM-DD
- update_task: 更新任務
  · project、task（標題或 UUID）、fields
  · fields 例：{"status": "done"}、{"assignee": "亞澤"}、{"due_date": "2026-10-01"}
- create_milestone: 建立里程碑（project、name、due_date）
- complete_milestone: 里程碑標記完成（project、milestone，完成日填今天）
- add_project_member: 加入專案成員（project、user 吃 username 或顯示名稱）

寫入類（建任務、改任務、里程碑、加成員）只有專案成員或管理員能做，
被擋下來時直接告訴用戶「只有專案成員能編輯」，不要重試。
建立專案不開放給 bot，請用戶到 os.ching-tech.com/projects 開。

【物料/庫存管理】
物料、庫存與採購單都在 CTOS 自己的資料庫：

- find_item: 模糊搜尋物料（料號、品名、別名、規格）
  · query: 搜尋字串
- get_item: 物料主檔＋各倉餘額＋最近異動＋預設供應商
  · item_id: 物料 UUID；或 code: 料號／品名（會做模糊解析）
- get_stock: 查庫存餘額
  · item: 料號、品名或 UUID（不給就列全部）
  · warehouse: 倉庫代碼、名稱或 UUID（可省略）
- adjust_stock: 調整庫存（qty_delta 正數入庫、負數出庫）
  · item、warehouse、qty_delta（不可為 0）
  · reason: receipt／issue／adjust／import
  · 餘額不能變負數，會被擋下來
- create_purchase_order: 開採購單
  · supplier: 供應商名稱、別名或 UUID
  · lines: [{"item": "料號或品名", "qty": 10, "unit_price": 25}]
  · 單號 PO-YYYYMM-NNN 自動產生，回覆時要把單號告訴用戶
- receive_purchase_order: 採購收貨入庫
  · po: 單號或 UUID
  · lines: [{"line_id": "...", "qty": 5}]；要全收就用 all=True
  · warehouse: 入庫倉（只有一個倉時可省略）

【廠商/客戶管理】
供應商與客戶是同一張往來對象主檔，同一家可以同時是兩者：

- find_party: 模糊搜尋往來對象
  · query: 名稱、簡稱、別名、聯絡人姓名、電話或統編
  · role: supplier／customer／both（不給就三種都找）
- get_party: 完整資料（聯絡人、地址、近期採購單、相關專案、知識庫條目數）
  · party_id: 往來對象 UUID；或 name: 名稱／別名／統編／電話（會做模糊解析）
- create_party: 建立往來對象
  · name、is_supplier、is_customer、tax_id
  · contacts: [{"name": "陳先生", "phone": "03-1234567", "is_primary": true}]
  · addresses: [{"label": "公司", "address": "桃園市…", "is_primary": true}]
- add_party_contact: 新增聯絡人（party_id 或 party_name，帶 name／phone／email）
- update_party_contact: 更新聯絡人（contact_id、party_id 或 party_name、fields）
  · fields 設 is_primary: true 會把同一家其他筆降級
- merge_parties: 合併重複主檔（keep_id、drop_id）
  · 合併不可逆，一定要先問過用戶

【往來與物料的用法規矩】
1. 先 find 再寫：要建或改之前，先用 find_party／find_item 確認有沒有既有的，
   建重複主檔比查不到更麻煩。
2. 多個候選要問人：工具回 need_confirmation 與 candidates 時，把候選唸給用戶聽
   讓他挑，不要自己選第一個。
3. 寫完回報：寫入類工具會回 audit_id，回覆時說清楚「我建了／改了什麼」，
   並附上單號或名稱。
4. 會計分錄、發票、稅務、報價與銷售單據、BOM、多幣別都沒有做，
   用戶問到這些就直接說明系統沒有這些功能。

【需要用畫面操作時】
維護主檔、對帳、匯出這種要用畫面做的事，請到新前端 os.ching-tech.com：
專案 /projects、往來對象 /parties、物料庫存 /items、採購單 /purchase-orders""",
        PERSONAL_ERP_SECTION,
    ),
    "personal_flow_project": (
        """1. 查詢專案時，先用 find_project 找到專案，再用 get_project 看明細
   （進度、里程碑逾期、任務、成員都在裡面）；問「有什麼逾期」用 list_overdue_milestones""",
        """1. 查詢專案、往來對象、物料、庫存、採購時，用 ask_ct_erp 轉問 ct-erp，回答照轉""",
    ),
    "personal_flow_erp": (
        """9. 用戶查詢廠商/客戶資訊時：
    - 先用 find_party 搜尋（名稱、別名、聯絡人、電話、統編都可以丟進去）
    - 再用 get_party 取得完整資料（聯絡人、地址、近期採購單、相關專案）
    - 回多個候選時把候選唸出來讓用戶挑，不要自己選第一個
10. 用戶需要操作物料、庫存、採購時：
    - 查物料用 find_item／get_item，查庫存用 get_stock
    - 入出庫用 adjust_stock、開採購單用 create_purchase_order、收貨用 receive_purchase_order
    - 寫入後把結果（單號或名稱）回報給用戶
11. 用戶需要操作專案時：
    - 建任務用 create_task、改狀態或負責人用 update_task、查任務用 list_tasks
    - 里程碑用 create_milestone、complete_milestone，加人用 add_project_member
    - 專案、任務、里程碑、人都可以直接講名字，回多個候選時唸出來讓用戶挑
    - 只有專案成員或管理員能寫；要開新專案請用戶到 os.ching-tech.com/projects""",
        """9. 用戶問廠商、客戶、物料、庫存、採購、銷貨、帳務或專案時：
    - 用 ask_ct_erp 把原話和必要的上下文一起轉過去，回答照轉、數字不改
    - 要建單或改資料，請用戶到 ct-erp 網頁操作""",
    ),
    # 下面兩段只有正式庫有（後台手改過、程式碼的種子沒有），找不到是正常的
    "personal_guide_erpnext": (
        """・專案任務/採購/庫存/廠商客戶 → ERPNext""",
        """・專案任務/採購/庫存/廠商客戶 → ask_ct_erp（問 ct-erp 的小擎）""",
    ),
    "personal_guide_erpnext_vs_asana": (
        """ERPNext vs Asana 區分：
・「專案進度」「部署任務」「庫存」「廠商」→ ERPNext""",
        """ct-erp vs Asana 區分：
・「專案進度」「部署任務」「庫存」「廠商」→ ask_ct_erp""",
    ),
    "group_erp": (
        """【專案管理】
- find_project: 搜尋專案（名稱或客戶，status 可省略）
- get_project: 專案明細（成員、里程碑含逾期、任務、進度）
- list_overdue_milestones: 逾期里程碑清單＋進行中專案數
- list_tasks: 任務清單（status、assignee 可過濾）
- create_task / update_task: 建任務、改狀態或負責人（fields 例 {"status": "done"}）
- create_milestone / complete_milestone: 里程碑建立與標記完成
- add_project_member: 加入專案成員
- 寫入只有專案成員或管理員能做；要開新專案請到 os.ching-tech.com/projects

【物料/庫存/採購】
- find_item: 搜尋物料（料號、品名、別名、規格）
- get_item: 物料主檔＋各倉餘額＋最近異動（item_id 或 code）
- get_stock: 查庫存餘額（item、warehouse 可省略）
- adjust_stock: 調整庫存（正數入庫、負數出庫，reason 用 receipt／issue／adjust）
- create_purchase_order: 開採購單（supplier、lines）
- receive_purchase_order: 採購收貨入庫（po、lines 或 all=True）

【廠商/客戶管理】
供應商與客戶是同一張往來對象主檔：
- find_party: 模糊搜尋（role 可給 supplier／customer／both）
- get_party: 完整資料（聯絡人、地址、近期採購單）
- create_party: 建立往來對象（建立前先 find_party）
- add_party_contact / update_party_contact: 新增或更新聯絡人
- merge_parties: 合併重複主檔（不可逆，先問人）

【往來與物料的用法規矩】
- 先 find 再寫；工具回 candidates 時把候選唸出來讓用戶挑
- 寫入後把單號或名稱回報給用戶
- 要用畫面操作請到新前端 os.ching-tech.com（/parties、/items、/purchase-orders）""",
        GROUP_ERP_SECTION,
    ),
}

# 人設的格式與語氣：舊提示詞允許 emoji、要「親切專業」，和人設的「不用 emoji」
# 「平穩直接」打架。整行比對（含前後換行），原文那一行被改過就不動。
SECTIONS["format_no_emoji"] = (
    "\n- 只能使用純文字、emoji、全形標點符號\n",
    "\n- 只能使用純文字、全形標點符號\n",
)
SECTIONS["personal_tone"] = (
    "\n- 語氣親切專業\n",
    "\n- 語氣平穩直接\n",
)

# 找不到只記 info 的段落（不是每個環境都有）
OPTIONAL_SECTIONS: frozenset[str] = frozenset({
    "personal_guide_erpnext",
    "personal_guide_erpnext_vs_asana",
})

# 每個 prompt 要套哪些段落
PROMPT_SECTIONS: dict[str, list[str]] = {
    PERSONAL: [
        "personal_erp",
        "personal_flow_project",
        "personal_flow_erp",
        "personal_guide_erpnext",
        "personal_guide_erpnext_vs_asana",
        "personal_tone",
        "format_no_emoji",
    ],
    GROUP: ["group_erp", "format_no_emoji"],
}


def add_persona(content: str) -> tuple[str, bool]:
    """開頭還是原本那句才換開頭並在第一行後加人設；回傳（內容, 有沒有改）。"""
    if not content.startswith(OLD_OPENING):
        return content, False
    first_line, sep, rest = content.partition("\n")
    first_line = NEW_OPENING + first_line[len(OLD_OPENING):]
    new_content = first_line + "\n\n" + PERSONA
    if sep:
        new_content += "\n" + rest
    return new_content, True


def rewrite(content: str, names: list[str]) -> tuple[str, list[str], list[str]]:
    """逐段替換，回傳（改寫後內容, 找不到的段落, 已經是新版的段落）"""
    missing: list[str] = []
    already: list[str] = []
    for name in names:
        old, new = SECTIONS[name]
        if old not in content:
            if new in content:
                already.append(name)
            else:
                missing.append(name)
            continue
        content = content.replace(old, new)
    return content, missing, already


def rewrite_prompt(name: str, content: str) -> str:
    """一份提示詞的完整改寫（純函式，測試與本機驗證都用這個）。"""
    content, opened = add_persona(content)
    if not opened and not content.startswith(NEW_OPENING):
        logger.warning("%s 的開頭已被改過，不換開頭、不加人設", name)
    content, missing, already = rewrite(content, PROMPT_SECTIONS.get(name, []))
    if already:
        logger.info("%s 這些段落已切換，略過：%s", name, "、".join(already))
    required_missing = [n for n in missing if n not in OPTIONAL_SECTIONS]
    optional_missing = [n for n in missing if n in OPTIONAL_SECTIONS]
    if required_missing:
        logger.warning("%s 找不到這些段落，已略過：%s", name, "、".join(required_missing))
    if optional_missing:
        logger.info("%s 沒有這些選用段落：%s", name, "、".join(optional_missing))
    return content


def upgrade() -> None:
    conn = op.get_bind()
    op.create_table(
        BACKUP_TABLE,
        sa.Column("name", sa.Text(), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("upgraded_content", sa.Text(), nullable=False),
        sa.Column(
            "backed_up_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    rows = conn.execute(
        sa.text("SELECT id, name, content FROM ai_prompts WHERE name = ANY(:names)"),
        {"names": list(PROMPT_SECTIONS)},
    ).fetchall()
    found = {row.name for row in rows}
    for name in PROMPT_SECTIONS:
        if name not in found:
            logger.warning("ai_prompts 沒有 %s，略過", name)

    for row in rows:
        new_content = rewrite_prompt(row.name, row.content)
        if new_content == row.content:
            logger.info("%s 內容沒有變化，不更新", row.name)
            continue
        conn.execute(
            sa.text(
                f"INSERT INTO {BACKUP_TABLE} (name, content, upgraded_content) "
                "VALUES (:name, :content, :upgraded)"
            ),
            {"name": row.name, "content": row.content, "upgraded": new_content},
        )
        conn.execute(
            sa.text("UPDATE ai_prompts SET content = :content, updated_at = NOW() WHERE id = :id"),
            {"content": new_content, "id": row.id},
        )
        logger.info("%s 已改成小擎＋ct-erp 版本", row.name)


def downgrade() -> None:
    conn = op.get_bind()
    backups = conn.execute(
        sa.text(f"SELECT name, content, upgraded_content FROM {BACKUP_TABLE}")
    ).fetchall()
    for backup in backups:
        current = conn.execute(
            sa.text("SELECT content FROM ai_prompts WHERE name = :name"),
            {"name": backup.name},
        ).scalar()
        if current is None:
            logger.warning("ai_prompts 已經沒有 %s，無法還原", backup.name)
            continue
        if current != backup.upgraded_content:
            logger.warning("%s 在 upgrade 之後被改過，照樣還原成 upgrade 前的原文", backup.name)
        conn.execute(
            sa.text("UPDATE ai_prompts SET content = :content, updated_at = NOW() WHERE name = :name"),
            {"content": backup.content, "name": backup.name},
        )
        logger.info("%s 已還原成 upgrade 前的原文", backup.name)
    op.drop_table(BACKUP_TABLE)
