# CTOS 的 Jinn 改問 ct-erp：身分串接＋改名 Jinn

2026-12-11，亞澤的 Claude 寫。取代 `2026-09-18-ct-erp-integration-design.md`（那份要 CTOS 用共用 AI_agent 帳號包 61 個 ERP 操作，作廢）。依據 ct-erp `DOCS/superpowers/specs/2026-10-01-jinn-assistant-design.md` 子專案 E 與 G：「.6 小擎完整負責 ERP；.11 遇到 ERP 問題轉過來」「標記 09-18 作廢、LINE bot 查空表止血」。

## 為什麼

亞澤要 Jinn 當公司唯一的 AI 中樞，員工只覺得窗口是同一個她（ct-erp 裡的小擎、LINE「擎添工業」bot、Telegram）。資料以 ct-erp 為準；往來對象、物料、採購、專案管理都不在 CTOS 另存一份。

現況（2026-12-11 唯讀查證）：
- CTOS 自己那 12 張 ERP／專案表（projects、project_members、milestones、tasks、parties、party_contacts、items、warehouses、stock_balances、stock_movements、purchase_orders、erp_audit）全是 0 筆。LINE bot 的 `erp`、`project` 技能查的就是這些空表，問了只會答「查無資料」或建出一份跟 ct-erp 分家的資料。
- 正式資料庫 `linebot-personal`、`linebot-group` 兩份提示詞裡寫了【專案管理】等段落，開頭是「你是擎添工業的 AI 助理」。
- .11 連得到 `http://192.168.11.6:8000`（ct-erp 後端，未帶帳密回 401）。

## 目標

1. CTOS 使用者在 CTOS 網頁把自己的 ct-erp 帳號綁一次。之後在 LINE／Telegram 私訊問 ERP 或專案的事，CTOS 的 Jinn 轉問 .6 小擎，用**提問者本人**在 ct-erp 的權限回答。
2. LINE bot 不再看得到、也不再用 CTOS 那些空表的 ERP／專案工具。
3. bot 的自稱改成小擎（Jinn），講話方式照 `ching-tech/brand` 的 `docs/10-jinn-persona.md`；群組裡叫「Jinn」「小擎」也會回。

## 不做（這次）

- 不刪那 12 張空表和它們的程式、桌面 app（下一步另開，資料確定沒人用再刪）。
- 不讓 CTOS 寫 ct-erp 資料。小擎本來就只能讀＋開開發票，這條不變。
- 不在 LINE 裡收 ct-erp 密碼（聊天紀錄會留明文）。綁定只在 CTOS 網頁做。
- 不改 LINE 官方帳號的顯示名稱（那是 LINE 後台手動設定）。

## 不能發生的事

- ct-erp 密碼被存起來、寫進 log、或出現在提示詞裡。
- A 綁的 ct-erp 權限被 B 用到（群組裡、或模型宣稱別人的 id）。
- 小擎拿著自己的 token 再呼叫自己（ct-erp 現有防線要保留）。
- 新 token 能改 ERP 資料。

## 做法（選定）

考慮過三種：
- A. 共用一個 AI_agent 帳號（09-18 方案）：權限是那個帳號的，不是提問者的，違反「不把一個人能看的資料講給另一個人」。不用。
- B. CTOS 存每個人的 ct-erp 帳密：密碼外流就是整個 ERP 帳號外流、不能只給讀取。不用。
- **C. 每人一枚 ct-erp 發的長期唯讀 token，用途 `ctos`，只准做「問小擎」這件事。** 選這個：權限是本人的、可撤銷、資料庫只存雜湊、CTOS 存的是加密後的 token。

### ct-erp（.6，repo ching-tech/ct-erp）

1. `api_tokens._WRITE_RULES` 加 `"ctos"`：只准
   - `POST /api/jinn/chats`
   - `POST /api/jinn/chats/{id}/messages`
   - `DELETE /api/users/me/ctos-link`
2. 新的 dependency `require_human_or_ctos`（放 `routers/users.py`）：帳密登入、或 purpose 是 `ctos` 的 token 都放行；`jinn`、`cli` token 一律 403（維持「小擎不能叫自己」）。`/api/jinn/chats`（建立、列自己的、讀單一）、`/chats/{id}/messages`、`/status` 改用它。`list_chats` 的 `all=1` 仍只給帳密登入的超級使用者。`/problems` 不變。
3. `POST /api/users/me/ctos-link`：只收帳密登入（`require_basic_user`）。發一枚 purpose `ctos`、唯讀、365 天、label `CTOS 綁定` 的 token，同時撤銷這個人之前所有 `ctos` token（一人只有一條綁定）。回 `{token, expires_at, username, display_name}`。
4. `DELETE /api/users/me/ctos-link`：帳密或 `ctos` token 都可以；撤銷這個人全部 `ctos` token。CTOS 解除綁定時呼叫。
5. 小擎被問時照舊另發一枚 30 分鐘的 `jinn` token，查資料的權限就是那個人的。對話照樣存在 `jinn_chats`，所以在 ct-erp 懸浮窗也看得到 LINE 上問過的紀錄（同一個她，記得同一件事）。
6. 測試：ctos token 可建對話、可發問、可撤銷自己；不能 GET ERP 以外的寫入、不能 POST 開發票、不能發 cli token；jinn token 仍然打不進 /api/jinn/*；撤銷後 401。
7. 部署照 ct-erp 現行流程（亞澤按上線），這份不自己部署。

### CTOS（.11，repo yazelin/ching-tech-os）

1. **資料表** `ct_erp_links`（alembic 新 migration）：`user_id`（PK，FK users，刪人連帶刪）、`erp_username`、`erp_display_name`、`token_encrypted`（`utils/crypto.encrypt_credential`）、`expires_at`、`erp_chat_id`（續問用，可空）、`erp_chat_used_at`、`linked_at`、`last_used_at`。
2. **設定** `CT_ERP_URL`，預設 `http://192.168.11.6:8000`；`CT_ERP_ASK_TIMEOUT_SEC` 預設 300。
3. **API**（登入的 CTOS 使用者，只能動自己的）：
   - `GET /api/ct-erp/link`：回有沒有綁、綁的 ct-erp 帳號名稱、到期日。不回 token。
   - `POST /api/ct-erp/link {username, password}`：拿這組帳密呼叫 ct-erp `POST /api/users/me/ctos-link`，存 token 後丟掉密碼。帳密錯回 400「ct-erp 帳號或密碼錯誤」；ct-erp 回 404 或 405（舊版還沒這個端點；它在 `/` 掛了 StaticFiles，沒有路由的 POST 可能回 405）回 502「ct-erp 還沒更新到支援綁定的版本」。密碼不進 log、不進例外訊息。
   - `DELETE /api/ct-erp/link`：呼叫 ct-erp 撤銷（失敗也照刪本地，並記警告），刪本地那列。
4. **介面**：系統設定 app 加一區「ct-erp 帳號」：未綁定顯示帳號、密碼兩格和「綁定」；已綁定顯示「已綁定：顯示名稱（帳號）」「到期日」和「解除綁定」。說明一句：「綁定後在 LINE／Telegram 私訊問 ERP 的事，小擎會用你在 ct-erp 的權限查。」
5. **MCP 工具 `ask_ct_erp(question, ctos_user_id)`**（新檔 `services/mcp/ct_erp_tools.py`，身分走既有 `resolve_ctos_user_id`／`resolve_bot_identity`，模型給的 id 不算數）：
   - 在群組裡呼叫 → 回「ERP 的資料只在私訊回答，請私訊我。」不打 ct-erp。
   - 只有伺服器注入 `CTOS_CT_ERP_ALLOWED=1` 的連線能用：bot 一對一私訊、CTOS 網頁聊天。LINE 多人聊天室（room，沒有 group_id）同樣回請私訊；排程任務會用建立者的 `CTOS_USER_ID` 跑、結果推到別處，不注入這個旗標，一律拒絕。
   - 沒綁 CTOS 帳號 → 走既有 `require_bound_user` 的訊息。
   - 綁了 CTOS 但沒綁 ct-erp → 回「你還沒綁 ct-erp 帳號：到 CTOS 的系統設定 →『ct-erp 帳號』輸入 ct-erp 的帳密綁一次。」
   - 有綁：同一個人 30 分鐘內續問就沿用 `erp_chat_id`，否則建新對話；送訊息、讀 SSE 到 `done`／`error`，把 `text` 事件串起來（遇 `reset` 清空，跟 ct-erp 那邊一致）回給模型。回 401 或綁定過期 → 刪本地綁定（只刪 token 還是這一份的那列，避免問到一半時使用者重綁、舊提問把新綁定刪掉）、回「ct-erp 的綁定失效了，請到 CTOS 系統設定重新綁定。」token 解不開（多半是 `BOT_SECRET_KEY` 換了）→ 不刪綁定、記錯誤 log、回「ct-erp 綁定讀不出來，請通知管理員。」逾時或連不上 → 回「ct-erp 的小擎現在沒回應」，不重試。
   - 回給模型的內容開頭標明「以下是 ct-erp 小擎查到的結果」，讓模型照轉不改數字。
6. **技能**：新增 `skills/ct-erp/SKILL.md`，allowed-tools `ask_ct_erp`，說明：往來對象、物料、庫存、採購、銷貨、傳票、收付款、專案管理，一律用 `ask_ct_erp` 把使用者的原話（補上必要的上下文）轉過去，回答照轉；不要自己編數字。原本的 `erp`、`project` 技能停用（讓 bot 載不到，檔案與工具程式碼先留，下一步連表一起刪）。
7. **提示詞**：
   - 程式裡的預設提示詞（`LINEBOT_PERSONAL_PROMPT`、`LINEBOT_GROUP_PROMPT`、`_build_seed_prompt`）開頭改成「你是小擎（英文名 Jinn），擎添工業的 AI 助理」，並加一段人設（取 `10-jinn-persona.md` 的「怎麼講話」「不做的事」，照抄不改寫）。
   - alembic migration 改正式資料庫那兩份提示詞：只在開頭還是原本那句時才換開頭並加人設段；把【專案管理】這類指向空表工具的段落換成一段「ERP 與專案的事用 ask_ct_erp 問 ct-erp」。downgrade 要能還原原文（migration 裡存舊內容，或另存備份表）。改之前先在測試資料庫用正式那兩份內容的副本驗過（內容要從正式庫唯讀抓，不准寫回）。
8. **觸發名稱**：`line_bot_trigger_names` 預設值加 `Jinn`、`小擎`（比對不分大小寫，不另列 `jinn`）。Telegram 群組原本只認 @bot 帳號與回覆 bot 的訊息，另外加上訊息裡有「@Jinn」「@小擎」也觸發，和 LINE 同一個「@名字」規則。
9. **文件**：09-18 規格檔頭標「已作廢，見本文件」；docs 裡 ERP／專案技能的說明改指向本文件。

## 驗收

- ct-erp：新測試全過、既有測試全過。
- CTOS：`ask_ct_erp` 各分支（群組、未綁、已綁成功、401、逾時）、綁定 API（成功、帳密錯、舊版 404、解除）、migration upgrade／downgrade 在測試庫來回一次內容一致，全部有測試。
- 兩邊上線後實測：亞澤或測試帳號在 CTOS 綁 ct-erp，LINE 私訊問「這個月採購單有幾張」，回答數字跟 ct-erp 懸浮窗問同一題一致；群組裡問會被請去私訊；ct-erp 懸浮窗看得到那則對話。

## 上線順序

ct-erp 先上（亞澤按上線）。CTOS 可以先上：ct-erp 還沒更新時，綁定會回「ct-erp 還沒更新到支援綁定的版本」，bot 的 ERP 問題會請人先綁定，不會壞。
