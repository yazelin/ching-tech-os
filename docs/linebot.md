# Line Bot 整合

> **注意**：資料庫表格已從 `line_*` 改名為 `bot_*`（如 `bot_messages`、`bot_groups`、`bot_users`、`bot_files`）。
> 服務層新增 `services/bot/` 核心模組，包含平台無關的 adapter、message、media、ai、agents 等抽象。

Line Bot 整合功能，實現 Line 訊息儲存、AI 助理回應、知識庫管理與公開分享。

## Bot 憑證管理

Line Bot 憑證支援兩種來源，資料庫設定優先於環境變數：

| 來源 | 優先順序 | 說明 |
|------|----------|------|
| **資料庫**（`bot_settings` 表） | 優先 | 透過管理介面設定，AES-256-GCM 加密儲存 |
| **環境變數** | 備用 | `CHING_TECH_LINE_CHANNEL_SECRET` 等 |

**管理 API**（需管理員權限）：

| 方法 | 端點 | 說明 |
|------|------|------|
| GET | `/api/admin/bot-settings/line` | 取得憑證狀態（遮罩顯示） |
| PUT | `/api/admin/bot-settings/line` | 更新 Line Bot 憑證 |
| DELETE | `/api/admin/bot-settings/line` | 清除憑證（回退至環境變數） |
| POST | `/api/admin/bot-settings/line/test` | 測試連線 |

> 憑證使用 AES-256-GCM 加密儲存，需設定 `BOT_SECRET_KEY` 環境變數。詳見 [安全機制](security.md)。

## 架構

```
Line Platform
     │
     ▼ Webhook
┌─────────────────────────────────────────────────────────────────┐
│  FastAPI                                                         │
│  ┌─────────────┐    ┌─────────────────────────────────────────┐ │
│  │ linebot_    │    │ linebot_ai.py                           │ │
│  │ router.py   │───▶│ - process_message_with_ai               │ │
│  │ - webhook   │    │ - call_claude_with_tools                │ │
│  └─────────────┘    └──────────────┬──────────────────────────┘ │
│         │                          │                             │
│         ▼                          ▼                             │
│  ┌─────────────┐    ┌─────────────────────────────────────────┐ │
│  │ bot_line/   │    │ mcp_server.py                           │ │
│  │ - 儲存訊息  │    │ - 專案：query/create/add_member/...     │ │
│  │ - 用戶管理  │    │ - 知識庫：search/get/update/add_note/...│ │
│  │ - 群組管理  │    │ - 附件：add/get/update_attachment       │ │
│  │ - 檔案儲存  │    │ - NAS：search_nas_files/prepare_file    │ │
│  │ - 回覆訊息  │    │ - 分享：create_share_link               │ │
│  └─────────────┘    └─────────────────────────────────────────┘ │
│         │                                                        │
│         ▼                                                        │
│  ┌─────────────┐    ┌─────────────┐                             │
│  │ PostgreSQL  │    │ NAS 檔案    │                             │
│  │ bot_*       │    │ 附件儲存    │                             │
│  └─────────────┘    └─────────────┘                             │
└─────────────────────────────────────────────────────────────────┘
```

## 功能總覽

| 功能 | 說明 |
|------|------|
| 訊息儲存 | 自動儲存所有群組/個人訊息到資料庫 |
| 檔案儲存 | 圖片、檔案自動下載到 NAS |
| AI 對話 | 個人/群組對話支援 AI 助理 |
| 自訂記憶 | 群組/個人可設定自訂記憶，讓 AI 記住特定指示 |
| AI 圖片生成 | 根據文字描述生成圖片、編輯圖片（支援 Hugging Face FLUX 備用） |
| 簡報生成 | 根據主題或大綱生成 PowerPoint 簡報 |
| MD2PPT/MD2DOC 文件轉換 | 透過對話產生可線上編輯的簡報（PPT）或文件（Word） |
| 文件讀取 | 支援讀取 Word、Excel、PowerPoint、PDF 文件內容 |
| ERP 與專案（ct-erp） | 私訊問廠商／客戶、物料庫存、採購、帳務、專案，轉問 ct-erp 的小擎、用本人在 ct-erp 的權限回答（要先在系統設定綁 ct-erp 帳號；群組只請人私訊） |
| 知識庫 | 透過對話新增筆記、搜尋知識、管理附件、讀取附件內容 |
| NAS 檔案搜尋 | 搜尋並發送 NAS 共享檔案（圖片直接發送） |
| 媒體下載 | 從網路下載影片/音訊檔案到 NAS |
| 逐字稿轉錄 | 將影片/音訊轉錄為逐字稿文字 |
| 語音合成 | 文字轉語音（TTS），可設定群組自動語音觸發 |
| 公開分享 | 建立知識庫/專案/檔案的公開連結分享給外部人員 |
| 群組 Mention | 群組對話回覆時 @ 提及發問用戶，讓用戶收到通知 |
| 回覆引用 | 回覆文字訊息時自動帶入被回覆的內容 |
| 歡迎訊息 | 加好友（FollowEvent）時自動推送歡迎訊息，引導帳號綁定 |
| 統一斜線指令 | /start、/help、/reset、/debug、/agent，與 Telegram 共用 CommandRouter |
| 管理員診斷 | /debug 指令透過 AI Agent 分析系統日誌（僅管理員） |
| Agent 切換 | /agent 指令切換對話使用的 AI Agent（僅管理員，支援群組和個人） |
| 受限模式 Agent | /agent restricted 指令設定群組中未綁定用戶使用的 AI Agent |
| 受限模式設定 | 未綁定用戶的歡迎訊息、綁定提示、頻率限制訊息等可自訂 |
| 排程任務 | 管理定時推播、排程工作等自動化任務 |
| 網頁瀏覽 | 透過 AI 瀏覽網頁擷取內容 |
| 檔案庫歸檔 | 將 NAS 檔案歸檔至檔案庫（Library） |

## 資料表

### bot_groups
群組資訊，可綁定專案。

| 欄位 | 類型 | 說明 |
|------|------|------|
| id | UUID | 內部 ID |
| platform_group_id | VARCHAR(64) | 平台群組 ID |
| name | VARCHAR(256) | 群組名稱 |
| picture_url | TEXT | 群組頭像 |
| member_count | INTEGER | 成員數量 |
| project_id | UUID | 綁定的專案 |
| is_active | BOOLEAN | 是否使用中 |
| allow_ai_response | BOOLEAN | 是否允許 AI 回應 |
| platform_type | VARCHAR(20) | 平台類型（line/telegram） |
| active_agent_id | UUID | 已綁定用戶的 Agent 偏好（FK → ai_agents） |
| restricted_agent_id | UUID | 未綁定用戶的 Agent 偏好（FK → ai_agents） |
| voice_settings | JSON | 語音合成設定 |
| voice_auto_trigger | BOOLEAN | 是否自動觸發語音回應 |

### bot_users
用戶資訊。

| 欄位 | 類型 | 說明 |
|------|------|------|
| id | UUID | 內部 ID |
| platform_user_id | VARCHAR(64) | 平台用戶 ID |
| display_name | VARCHAR(256) | 顯示名稱 |
| picture_url | TEXT | 用戶頭像 |
| status_message | TEXT | 狀態訊息 |
| language | VARCHAR(16) | 語言 |
| user_id | INTEGER | 對應的系統用戶 |
| is_friend | BOOLEAN | 是否為好友 |
| conversation_reset_at | TIMESTAMPTZ | 對話重置時間 |
| platform_type | VARCHAR(20) | 平台類型（line/telegram） |
| active_agent_id | UUID | Agent 偏好（FK → ai_agents） |
| restricted_agent_id | UUID | 受限模式 Agent 偏好（FK → ai_agents，預留） |

### bot_messages
所有訊息記錄。

| 欄位 | 類型 | 說明 |
|------|------|------|
| id | UUID | 內部 ID |
| message_id | VARCHAR(64) | 平台訊息 ID |
| bot_user_id | UUID | 發送者（FK → bot_users） |
| bot_group_id | UUID | 群組（NULL=個人，FK → bot_groups） |
| message_type | VARCHAR(32) | 訊息類型 |
| content | TEXT | 訊息內容 |
| file_id | UUID | 關聯檔案（FK → bot_files） |
| is_from_bot | BOOLEAN | 是否為 Bot 發送 |
| ai_processed | BOOLEAN | 是否已 AI 處理 |
| platform_type | VARCHAR(20) | 平台類型（line/telegram） |

### bot_files
檔案記錄。

| 欄位 | 類型 | 說明 |
|------|------|------|
| id | UUID | 內部 ID |
| message_id | UUID | 關聯訊息（FK → bot_messages） |
| file_type | VARCHAR(32) | 檔案類型（image/file/video/audio） |
| file_name | VARCHAR(512) | 原始檔名 |
| file_size | INTEGER | 檔案大小 |
| mime_type | VARCHAR(128) | MIME 類型 |
| nas_path | TEXT | NAS 儲存路徑 |
| thumbnail_path | TEXT | 縮圖路徑 |
| duration | INTEGER | 媒體時長（秒） |
| platform_type | VARCHAR(20) | 平台類型（line/telegram） |

### bot_group_memories
群組自訂記憶。

| 欄位 | 類型 | 說明 |
|------|------|------|
| id | UUID | 內部 ID |
| bot_group_id | UUID | 群組（FK → bot_groups） |
| title | VARCHAR(128) | 記憶標題 |
| content | TEXT | 記憶內容 |
| is_active | BOOLEAN | 是否啟用 |

### bot_user_memories
用戶自訂記憶。

| 欄位 | 類型 | 說明 |
|------|------|------|
| id | UUID | 內部 ID |
| bot_user_id | UUID | 用戶（FK → bot_users） |
| title | VARCHAR(128) | 記憶標題 |
| content | TEXT | 記憶內容 |
| is_active | BOOLEAN | 是否啟用 |

### bot_usage_tracking
未綁定用戶的使用量追蹤（頻率限制用）。

| 欄位 | 類型 | 說明 |
|------|------|------|
| bot_user_id | UUID | 用戶（FK → bot_users） |
| period_type | VARCHAR | 週期類型（hourly/daily） |
| period_key | VARCHAR | 週期 key |
| message_count | INTEGER | 訊息計數 |

## API 端點

### Webhook

```
POST /api/bot/line/webhook
```

Line 平台的 Webhook 端點，需在 Line Developers Console 設定。

### 群組管理

```
GET /api/bot/groups
GET /api/bot/groups/{group_id}
POST /api/bot/groups/{group_id}/bind-project
DELETE /api/bot/groups/{group_id}/bind-project
DELETE /api/bot/groups/{group_id}
```

> **刪除群組**：刪除群組會級聯刪除相關訊息（`bot_messages`）和檔案記錄（`bot_files`），但 NAS 實體檔案不會被刪除。

### 用戶管理

```
GET /api/bot/users
GET /api/bot/users/{user_id}
```

### 訊息查詢

```
GET /api/bot/messages?group_id=xxx&page=1&page_size=50
```

## AI 處理邏輯

### 黑名單檢查

受限模式最先執行黑名單檢查。`bot_users.is_blocked = true` 的用戶訊息靜默忽略，不進入任何後續流程。管理員可在 Bot 管理的「黑名單」tab 封鎖/解封用戶。

### Intent Guard（意圖守門員）

在 AI 處理前，系統會進行意圖過濾（若 Agent 有啟用 `settings.intent_guard`）：

1. 全域檢查：`INTENT_GUARD_ENABLED` 環境變數
2. Agent 檢查：`settings.intent_guard.enabled`
3. 關鍵字快速匹配（`allow_keywords` / `block_keywords`，不需 AI）
4. Haiku AI 意圖分類

三種判定結果：
- **allow**：放行進入主 AI 流程
- **reject**：直接回覆 `reject_message`，不進主 Agent
- **direct**：由 Haiku 直接回覆，不進主 Agent

已綁定和未綁定用戶都會過 Guard。詳見 [AI Agent 設計 - Intent Guard](ai-agent-design.md#intent-guard意圖守門員)。

### 觸發條件

- **個人對話**：所有訊息都觸發 AI 處理
- **群組對話**：Bot 被 @ 提及、或回覆 Bot 訊息時觸發

### 群組回覆 Mention

在群組對話中，Bot 回覆時會自動 @ 提及發問的用戶：
- 使用 Line Messaging API 的 `TextMessageV2` + `MentionSubstitutionObject` 實現
- 被 mention 的用戶會收到 Line 的提及通知
- 個人對話不使用 mention（一對一不需要）

### Agent 設定

系統預設兩個 Line Bot Agent（儲存在 `ai_agents` 表）：

| Agent | 模型 | 用途 |
|-------|------|------|
| `linebot-personal` | claude-sonnet | 個人對話，完整 prompt |
| `linebot-group` | claude-haiku | 群組對話，精簡 prompt |

Prompt 內容可透過「AI 管理」應用程式修改。

### 受限模式設定

未綁定用戶在 `restricted` 模式下的所有面向用戶文字，皆可透過 `bot-restricted` Agent 的 `settings` JSONB 欄位自訂，在「AI 管理」介面中修改。

| Settings Key | 說明 | 支援變數 |
|-------------|------|---------|
| `welcome_message` | `/start` 指令與加好友歡迎訊息 | 無 |
| `binding_prompt` | `reject` 模式拒絕時的綁定提示 | 無 |
| `rate_limit_hourly_msg` | 每小時頻率超限訊息 | `{limit}`、`{count}` |
| `rate_limit_daily_msg` | 每日頻率超限訊息 | `{limit}`、`{count}` |
| `disclaimer` | 附加在受限模式 AI 回應後的免責聲明 | 無 |
| `error_message` | AI 處理失敗時的錯誤訊息 | 無 |

> **變數替換**：訊息模板支援 `{variable}` 格式變數，未知變數會保留原文不會報錯。空字串或未設定時使用程式碼中的預設值。

### 斜線指令

LINE 和 Telegram 共用 `CommandRouter` 框架（`services/bot/commands.py`），所有指令統一定義在 `services/bot/command_handlers.py`。

| 指令 | 說明 | 別名 | 權限 |
|------|------|------|------|
| `/start` | 歡迎訊息（功能介紹 + 帳號綁定步驟） | - | 不需綁定 |
| `/help` | 動態列出所有已註冊的可用指令 | `/說明` | 不需綁定 |
| `/reset` | 重置對話歷史 | `/新對話`、`/清除對話`、`/忘記` 等 | 不需綁定 |
| `/debug` | 管理員系統診斷（AI 分析 logs） | `/診斷`、`/diag` | 需綁定 + 管理員 |
| `/agent` | 切換對話使用的 AI Agent | `/切換助理` | 需綁定 + 管理員 |

> **指令開關**：可透過環境變數 `BOT_CMD_DISABLED`（逗號分隔）停用特定指令。
> **歡迎訊息**：用戶加好友（FollowEvent）時自動推送歡迎訊息，內容與 `/start` 指令相同。

### Agent 切換（/agent 指令）

管理員可以在個人或群組對話中切換使用的 AI Agent，用於測試不同客戶的 Agent 設定。

| 用法 | 說明 |
|------|------|
| `/agent` | 顯示目前 Agent 和可切換清單（帶序號） |
| `/agent <name>` | 用名稱切換（如 `/agent jfmskin-edu`） |
| `/agent <number>` | 用編號切換（如 `/agent 1`） |
| `/agent reset` | 恢復預設 Agent |
| `/agent restricted` | 顯示目前受限模式 Agent 和可切換清單（群組限定） |
| `/agent restricted <name>` | 切換受限模式 Agent（如 `/agent restricted jfmskin-edu`） |
| `/agent restricted <number>` | 用編號切換受限模式 Agent |
| `/agent restricted reset` | 重置受限模式 Agent 為預設（bot-restricted） |

**切換範圍**：群組中切換只影響該群組，個人對話中切換只影響個人。不同群組可以同時使用不同 Agent。

**受限模式 Agent**：群組中可透過 `/agent restricted` 設定未綁定用戶使用的 AI Agent。例如設定 `jfmskin-edu` 作為受限 Agent，讓未綁定用戶也能使用衛教功能。未設定時預設使用 `bot-restricted`。settings（rate_limit、disclaimer 等全域模板）始終從 `bot-restricted` 讀取，AI prompt/tools/model 從實際選用的 Agent 讀取。

**可選標記**：Agent 需在 `ai_agents.settings` 中設定 `"user_selectable": true` 才會出現在可切換清單。預設的系統 Agent 不可切換。

**資料儲存**：
- 已綁定用戶偏好：`bot_users.active_agent_id`（個人）和 `bot_groups.active_agent_id`（群組）
- 受限模式偏好：`bot_groups.restricted_agent_id`（群組）和 `bot_users.restricted_agent_id`（預留）
- 皆為 FK 指向 `ai_agents.id`，Agent 被刪除時自動恢復預設（`ON DELETE SET NULL`）

### 對話歷史

- 每個用戶/群組維護獨立的對話歷史
- 對話歷史儲存在 `ai_conversations` 和 `ai_conversation_messages` 表
- 用戶可發送 `/新對話` 或 `/reset` 清除歷史

### MCP 工具

AI 助理可使用的工具（完整列表見 [docs/mcp-server.md](mcp-server.md)）：

**ERP 與專案（轉問 ct-erp）**

2026-12-11 起往來對象、物料、庫存、採購、銷貨、傳票、收付款、專案管理都以 ct-erp 為準，
bot 用 `ask_ct_erp` 轉問 ct-erp 的小擎（規格 `docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md`）。
下面「專案管理」「往來與物料」兩組工具查的是 CTOS 自己的空表，已對 AI 停用（不列給 bot、
硬叫會被擋），`skills/erp`、`skills/project` 也不再載入；程式碼先留，下一步連表一起刪。
bot 自稱小擎（Jinn），群組裡 `@Jinn`、`@小擎` 也會觸發（LINE 與 Telegram 都是）。
`ask_ct_erp` 只在一對一私訊與網頁聊天能用；群組、LINE 多人聊天室（room）、排程任務都會被擋。

**專案管理（已對 AI 停用）**

`services/mcp/project_tools.py` 提供 `find_project`、`get_project`、
`list_overdue_milestones`、`list_tasks`、`create_task`、`update_task`、
`create_milestone`、`complete_milestone`、`add_project_member` 九支工具
（migration 033 把 prompt 切過去）。寫入類要 admin 或該專案成員；
建立專案不開放給 bot，prompt 會把人導到 os.ching-tech.com/projects。

**往來與物料（取代 ERPNext；已對 AI 停用）**

2026-09 起供應商／客戶、物料庫存與採購改用 CTOS 自己的資料庫
（`services/mcp/erp_tools.py`），原本的 `mcp__erpnext__*` 工具不再出現在 prompt 裡。
ERPNext 停用步驟見規格 `docs/superpowers/specs/2026-09-12-ai-native-erp-design.md` 第七節。

- `find_party` / `get_party` / `create_party` - 往來對象搜尋、明細、建立
- `add_party_contact` / `update_party_contact` - 聯絡人維護
- `merge_parties` - 合併重複主檔（不可逆）
- `find_item` / `get_item` / `get_stock` - 物料與庫存查詢
- `adjust_stock` - 入出庫調整
- `create_purchase_order` / `receive_purchase_order` - 開採購單與收貨入庫

**知識庫**
- `search_knowledge` - 搜尋知識庫
- `get_knowledge_item` - 取得完整內容
- `update_knowledge_item` - 更新知識（可更新標題、內容、標籤、類型、層級等）
- `delete_knowledge_item` - 刪除知識
- `add_note` - 新增純文字筆記（自動判定 scope）
- `add_note_with_attachments` - 新增筆記並加入附件（自動判定 scope）

> **知識庫 Scope 自動判定**：透過 Line Bot 建立的知識會根據對話來源自動設定 scope：
> - **個人對話 + 已綁定 CTOS 帳號** → `personal`（僅建立者可編輯）
> - **群組對話 + 群組已綁定專案** → `project`（專案成員可編輯）
> - **其他情況** → `global`（全域，僅 global_write 權限可編輯）

**知識庫附件**
- `get_message_attachments` - 查詢對話中的附件（圖片、檔案）
- `add_attachments_to_knowledge` - 為現有知識新增附件
- `get_knowledge_attachments` - 查詢知識庫附件列表
- `update_knowledge_attachment` - 更新附件說明
- `read_knowledge_attachment` - 讀取知識庫附件的文字內容（Word/Excel/PDF 等）

**自訂記憶**
- `add_memory` - 新增自訂記憶
- `get_memories` - 查詢記憶列表
- `update_memory` - 更新記憶內容或啟用/停用狀態
- `delete_memory` - 刪除記憶

**群組專用**
- `summarize_chat` - 取得群組聊天記錄摘要

**NAS 檔案搜尋**
- `search_nas_files` - 搜尋 NAS 共享檔案
- `get_nas_file_info` - 取得檔案詳細資訊
- `prepare_file_message` - 準備檔案訊息供回覆
- `read_document` - 讀取文件內容（Word/Excel/PowerPoint/PDF）

**NAS 檔案庫**
- `list_library_folders` - 列出檔案庫資料夾
- `archive_to_library` - 將 NAS 檔案歸檔至檔案庫

**分享功能**
- `create_share_link` - 建立公開分享連結（支援知識庫、專案、NAS 檔案）

**簡報生成**
- `generate_presentation` - 生成 PowerPoint 簡報（可指定主題或傳入大綱 JSON）

**MD2PPT/MD2DOC 文件轉換**
- `generate_md2ppt` - 產生 MD2PPT 格式簡報，建立帶密碼的分享連結，可線上編輯並匯出 PPTX
- `generate_md2doc` - 產生 MD2DOC 格式文件，建立帶密碼的分享連結，可線上編輯並匯出 Word
- `share_knowledge_attachment` - 分享知識庫中的 .md2ppt 或 .md2doc 附件

**AI Skills**
- `run_skill_script` - 執行 Skill 腳本（含 native base/file-manager、media-downloader、media-transcription）

**媒體工具**
- `download_web_image` - 下載網路圖片到 NAS
- `download_web_file` - 下載網路檔案到 NAS
- `convert_pdf_to_images` - 將 PDF 轉為圖片
- `send_nas_file` - 透過 Bot 發送 NAS 檔案

**語音合成**
- `text_to_speech` - 文字轉語音（TTS）

**網頁瀏覽**
- `browse_webpage` - 瀏覽網頁並擷取內容

**排程任務**
- `manage_scheduled_task` - 管理排程任務（建立、更新、刪除）
- `list_scheduled_tasks` - 列出排程任務

**AI 圖片生成**（需設定 nanobanana MCP Server，支援 Hugging Face FLUX 備用）
- `mcp__nanobanana__generate_image` - 根據文字描述生成圖片
- `mcp__nanobanana__edit_image` - 編輯/修改現有圖片

### 使用情境範例

**建立專案並新增成員**
```
用戶：幫我建立一個「水切爐改善」專案，成員有張三和李四
AI：（使用 create_project 建立專案）
AI：（使用 add_project_member 新增張三）
AI：（使用 add_project_member 新增李四）
AI：已建立專案「水切爐改善」，並新增成員張三、李四
```

**將對話中的圖片加入知識庫**
```
用戶：把剛剛那張圖加到知識庫，標題叫「水切爐改善方案」
AI：（使用 get_message_attachments 查詢最近的圖片）
AI：（使用 add_note_with_attachments 建立筆記並加入圖片）
AI：已建立知識「水切爐改善方案」並加入 1 張圖片
```

**建立分享連結**
```
用戶：幫我分享 kb-015 給客戶看
AI：（使用 create_share_link 建立連結）
AI：分享連結已建立！
    連結：https://xxx/share/abc123
    有效至 2026-01-07 19:00
```

**搜尋並發送 NAS 檔案**
```
用戶：給我甲乙的 layout 圖
AI：（使用 search_nas_files 搜尋）
AI：（找到多個檔案，列出供用戶選擇）
用戶：第二個
AI：（使用 prepare_file_message 準備檔案）
AI：（直接發送圖片到 Line）
```

**發送多張圖片**
```
用戶：給我那個資料夾的圖
AI：（搜尋找到 10 張圖片）
AI：這個資料夾有 10 張圖，我先傳 4 張給你看，其他的附上連結：
AI：（發送 4 張 ImageMessage + 文字訊息含 6 個連結）
```

**AI 圖片生成**
```
用戶：畫一隻可愛的貓
AI：（使用 generate_image 生成圖片）
AI：（使用 prepare_file_message 準備發送）
AI：好的，我幫你畫了一隻貓 👇
AI：（顯示生成的圖片）
```

**編輯 AI 生成的圖片**
```
用戶：（回覆 Bot 發送的圖片）把背景改成藍色
AI：（查詢 bot_files 取得原圖路徑）
AI：（使用 edit_image 編輯圖片）
AI：已修改背景顏色 👇
AI：（顯示編輯後的圖片）
```

**以圖生圖**
```
用戶：（回覆一張自己上傳的圖）畫類似風格的狗
AI：（取得用戶圖片路徑作為參考）
AI：（使用 generate_image 生成類似風格的圖）
AI：參考你的圖片風格畫了一隻狗 👇
```

**設定自訂記憶**
```
用戶：記住，回覆時用正式語氣，稱呼我為「張經理」
AI：（使用 add_memory 新增記憶）
AI：好的，我已記住這項設定！
```

**查詢與管理記憶**
```
用戶：我之前設定了哪些記憶？
AI：（使用 get_memories 查詢）
AI：目前有 2 條記憶：
    1. ✅ 回覆時用正式語氣
    2. ✅ 稱呼我為「張經理」
```

**生成簡報**
```
用戶：幫我做一份 AI 在製造業應用的簡報，5 頁
AI：（使用 generate_presentation 生成）
AI：簡報已生成，共 5 頁！
    下載連結：https://xxx/share/abc123
```

**MD2PPT 製作可編輯簡報**
```
用戶：幫我做產品介紹的投影片，要科技感
AI：（使用 generate_md2ppt 生成）
AI：簡報已產生！
    🔗 編輯連結：https://md-2-ppt-evolution.vercel.app/?shareToken=xxx
    🔑 存取密碼：1234
    📥 可線上編輯後匯出 PPTX
```

**MD2DOC 製作可編輯文件**
```
用戶：幫我寫一份設備操作 SOP
AI：（使用 generate_md2doc 生成）
AI：文件已產生！
    🔗 編輯連結：https://md-2-doc-evolution.vercel.app/?shareToken=xxx
    🔑 存取密碼：5678
    📥 可線上編輯後匯出 Word
```

## 設定

### 環境變數

```bash
# Line Bot 設定
CHING_TECH_LINE_CHANNEL_SECRET=your_channel_secret
CHING_TECH_LINE_CHANNEL_ACCESS_TOKEN=your_channel_access_token

# NAS 設定（附件儲存）
CHING_TECH_LINEBOT_NAS_HOST=192.168.1.xxx
CHING_TECH_LINEBOT_NAS_USER=username
CHING_TECH_LINEBOT_NAS_PASSWORD=password
CHING_TECH_LINEBOT_NAS_SHARE=share_name
CHING_TECH_LINEBOT_NAS_PATH=linebot/files
```

### Line Developers Console 設定

1. 建立 Messaging API Channel
2. 設定 Webhook URL: `https://your-domain/api/bot/line/webhook`
3. 啟用 Webhook
4. 取得 Channel Secret 和 Channel Access Token

### AI 圖片生成設定

需要設定 nanobanana MCP Server（使用 Google Gemini API）：

1. 在 `.mcp.json` 加入設定（參考 `.mcp.json.example`）：
```json
{
  "mcpServers": {
    "nanobanana": {
      "command": "npx",
      "args": ["-y", "@anthropics/create-mcp", "@willh/nano-banana-mcp"],
      "env": {
        "GOOGLE_GENERATIVE_AI_API_KEY": "your-gemini-api-key"
      }
    }
  }
}
```

2. 系統會自動建立 symlink 將生成圖片存到 NAS：
   - Symlink: `/tmp/ching-tech-os-cli/nanobanana-output`
   - 目標: `/mnt/nas/ctos/linebot/files/ai-images`

3. 生成的圖片會自動在 1 個月後清理（排程任務）

## 前端介面

桌面應用程式「Line Bot」提供：

- **群組標籤頁**：群組列表、專案綁定、最近訊息
- **用戶標籤頁**：用戶列表、系統帳號綁定
- **訊息標籤頁**：訊息瀏覽、群組篩選、附件預覽

## 檔案儲存

Line Bot 收到的檔案會自動下載並儲存到 NAS：

```
NAS/{linebot_path}/
├── {year}/
│   └── {month}/
│       ├── {uuid}_image.jpg
│       ├── {uuid}_document.pdf
│       └── ...
```

檔案路徑記錄在 `bot_files.nas_path`，可透過 `get_message_attachments` 工具查詢。

## 文件讀取

Line Bot 支援讀取常見文件格式的內容，讓 AI 可以進行總結、分析或查詢。

### 支援格式

| 格式 | 副檔名 | 說明 |
|------|--------|------|
| Word | .docx | 提取段落文字和表格內容 |
| Excel | .xlsx | 提取所有工作表的資料（以 \| 分隔欄位） |
| PowerPoint | .pptx | 提取所有投影片的文字內容 |
| PDF | .pdf | 提取文字層內容 |

> **舊版格式**：不支援 `.doc`、`.xls`、`.ppt` 舊版格式，上傳時會提示用戶轉存為新版格式。

### 使用方式

**用戶上傳文件到對話**
```
用戶：（上傳 report.docx）
用戶：幫我總結這份報告
AI：（自動讀取文件內容並分析）
AI：這份報告主要內容是...
```

**讀取 NAS 上的文件**
```
用戶：幫我看一下 NAS 上的那份 Excel
AI：（使用 search_nas_files 找到檔案）
AI：（使用 read_document 讀取內容）
AI：這份試算表包含 3 個工作表...
```

### 限制

- **檔案大小**：PDF/Word/PowerPoint 最大 10MB，Excel 最大 5MB
- **文字長度**：最大輸出 100,000 字元，超過會截斷
- **加密文件**：不支援有密碼保護的文件
- **純圖片 PDF**：掃描文件無法提取文字，建議截圖後上傳讓 AI 讀取

## 執行 Migration

```bash
cd backend
uv run alembic upgrade head
```

## Claude Code CLI 整合

MCP Server 使用 FastMCP 實作，支援 Claude Code CLI 使用。詳見 [docs/mcp-server.md](mcp-server.md)。

### 設定方式

在專案根目錄的 `.mcp.json` 加入（已設定完成）：

```json
{
  "mcpServers": {
    "ching-tech-os": {
      "command": "uv",
      "args": ["run", "python", "-m", "ching_tech_os.mcp_cli"],
      "cwd": "/home/ct/SDD/ching-tech-os/backend"
    }
  }
}
```

啟動 Claude Code CLI 時會自動載入專案的 MCP Server。
