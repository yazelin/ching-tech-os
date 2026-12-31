# ChingTech OS

擎添工業的內部管理系統，以 Web 桌面介面整合 AI、專案、知識庫等功能。

## 專案概述

ChingTech OS 是擎添工業內部使用的整合式工作平台，以 Web 技術實現類桌面的操作體驗。系統整合 AI 助手、專案管理、知識庫、Line Bot 等功能，讓團隊在同一平台上協作與追蹤工作進度。

## 功能截圖

| 桌面介面 | AI Log |
|:---:|:---:|
| ![桌面](demo/02-桌面概覽.png) | ![AI Log](demo/15-AI-Log.png) |

| Line Bot 管理 | 知識庫 |
|:---:|:---:|
| ![Line Bot](demo/11-LineBot-群組.png) | ![知識庫](demo/14-知識庫.png) |

更多截圖請參考 [demo/](demo/)

## 功能總覽

| 應用程式 | 狀態 | 說明 |
|----------|------|------|
| 桌面系統 | 完成 | 登入頁面、桌面佈局、視窗管理、Window Snap |
| 檔案管理 | 完成 | NAS 檔案瀏覽、上傳、下載、刪除、搜尋、預覽 |
| 終端機 | 完成 | PTY shell session、WebSocket 即時通訊、多終端機 |
| AI 助手 | 完成 | 對話介面、多對話管理、歷史持久化、Markdown 渲染 |
| AI 管理 | 完成 | Agent 設定、Prompt 管理、AI Log 查詢 |
| 知識庫 | 完成 | Markdown 知識管理、全文搜尋、版本歷史、附件管理、附件內容讀取、公開分享、個人/專案/全域 scope |
| 程式編輯器 | 完成 | code-server 整合（VS Code 體驗） |
| 文字檢視器 | 完成 | Markdown/JSON/YAML/XML 格式化顯示、語法色彩 |
| 專案管理 | 後端完成，新前端 ctos-web 進行中 | 專案主檔（客戶、負責人、狀態、起迄日）、成員、里程碑與逾期判定、任務與進度百分比、dashboard 摘要、綁定 Bot 群組與知識庫條目 |
| 往來與物料 | 後端完成，前端進行中 | 往來對象主檔（供應商／客戶合一、聯絡人、地址、別名模糊比對、重複合併）、物料主檔與多倉庫存（異動累計餘額、調撥、負庫存防呆）、採購單（自動單號、收貨入庫、取消）、稽核與軟刪除；MCP 工具是主要介面，REST 服務新前端 |
| 記憶管理 | 完成 | Line Bot 群組/個人自訂記憶、記憶啟用/停用 |
| Line Bot | 完成 | 群組管理、訊息記錄、用戶綁定、AI 對話整合、MCP 工具、NAS 檔案搜尋與發送、AI 圖片生成（含 Hugging Face FLUX 備用）、文件讀取、群組 @ 提及回覆、回覆引用、自訂記憶、物料/庫存管理、簡報生成、MD2PPT/MD2DOC 文件轉換、統一斜線指令（/start、/help、/reset、/debug、/agent）、歡迎訊息（加好友時自動推送）、Intent Guard 意圖過濾、月度 Token 上限、黑名單管理 |
| Telegram Bot | 完成 | Telegram 私訊/群組 AI 對話、帳號綁定、圖片/檔案接收、回覆引用、與 Line Bot 共用 MCP 工具、AI Agent 和斜線指令 |
| 訊息中心 | 完成 | 系統訊息、登入記錄追蹤、未讀狀態管理 |
| 使用者管理 | 完成 | CTOS 本地帳號管理、建立/編輯/重設密碼/停用/啟用/刪除使用者、清除密碼恢復 NAS 認證、功能權限設定 |
| 系統設定 | 完成 | 亮色/暗色主題切換、Bot 憑證管理、ct-erp 帳號綁定 |
| Jinn 工作狀態 | 完成 | 唯讀顯示 Jinn 開發代理的工作狀態與待處理事項，每 30 秒更新；app 權限預設關閉，管理員逐人開放 |
| AI Skills | 完成 | base/file-manager（script-first）、影片/音訊下載（media-downloader）、逐字稿轉錄（media-transcription）、Hub 安裝（ClawHub/SkillHub）、Skill script fallback 策略、背景研究（research-skill + Brave Search） |

## 近期架構更新（2026-03）

### 2026-12

- **移除 ERPNext 擴充包（`extends/erpnext`）**：它的三個 skill（`inventory`、`project-mgmt`、
  `vendor`）還會把「請使用 ERPNext」的說明與工具帶進 bot，問品項價格會先查 ERPNext、失敗才改問
  ct-erp。submodule、MCP server 註冊與 `/api/erp` proxy 一併移除（`ctos` CLI 0.2.0 之前的 `erp`
  子命令會收到 404）。部署機要另外搬走殘留的 `extends/erpnext` 資料夾，並從 `.mcp.json`
  （不在 git）刪掉 `erpnext`。

- **Jinn 改問 ct-erp（身分串接＋改名小擎）**：ERP 與專案的資料以 ct-erp（.6）為準。每個人在
  「系統設定 → ct-erp 帳號」用 ct-erp 帳密綁一次（CTOS 只存 ct-erp 發的 token，加密後存
  `ct_erp_links`，migration 034，密碼不存），之後在 LINE／Telegram 私訊問 ERP 或專案的事，
  `ask_ct_erp` 工具用提問者本人在 ct-erp 的權限轉問 ct-erp 的小擎；群組裡只請人私訊。
  CTOS 自己那幾張空的 ERP／專案表的 MCP 工具與 `erp`、`project` skill 對 AI 停用（桌面 app 與
  REST 不動，下一步連表一起刪）。bot 自稱改成小擎（Jinn），提示詞加上 brand 的人設
  （migration 035，downgrade 從備份表還原原文），群組裡叫「Jinn」「小擎」也會回。設定：
  `CT_ERP_URL`（預設 `http://192.168.11.6:8000`）、`CT_ERP_ASK_TIMEOUT_SEC`（預設 300）。
  規格 `docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md`。

- **Jinn 工作狀態（`jinn-status`）**：新桌面 app，唯讀顯示 Jinn（開發代理）的工作狀態：等你處理的事、
  正在做的工作、服務與計時器、待辦清單進度、Jinn 工單、ct-erp 開發票、小擎狀態與最新警告摘要。
  資料來源是同一台主機上 jinn-agent 每分鐘寫出的 JSON 快照，路徑由 `JINN_STATUS_FILE` 設定（預設
  `~/jinn/status/status.json`）；`GET /api/jinn-status` 回 `{data, ageSeconds, stale}`，超過 5 分鐘沒更新
  標為過期，檔案不存在、不是 JSON 物件或超過 2 MB 回 503。內容含開發工單、人名與錯誤訊息，app 權限
  **預設關閉**，由管理員在「系統設定 → 使用者管理 → 設定權限」逐人開放（管理員本來就全通）。

### 2026-09

- **往來與物料模組（後端）**：停用 ERPNext 後，供應商／客戶、物料庫存與採購改回自己的系統。
  十張表（migration 030）：`parties` / `party_contacts` / `party_addresses` / `items` /
  `warehouses` / `stock_balances` / `stock_movements` / `purchase_orders` /
  `purchase_order_lines` / `erp_audit`。設計原則是 AI 先行：23 支 MCP 工具是主要介面，
  輸入吃名稱與別名（pg_trgm 模糊比對＋統編／電話精確命中），解析到多個候選就回候選讓 agent
  問人，不自己猜；REST（`/api/parties` 等）只服務新前端，兩者共用同一層 service。
  每筆寫入同交易寫稽核並回 `audit_id`，主檔是軟刪除、採購單是取消不是刪。前端進行中。

- **bot 與舊程式切換到往來與物料模組**（2026-12-11 起 bot 改問 ct-erp，見上面 2026-12）：Line／Telegram bot 的 prompt（程式碼與
  `ai_prompts`，migration 032）、`skills/erp`、`skills/project`、ctos CLI 的 `erp`
  子命令與舊桌面都已改指新工具與新前端，不再出現 `mcp__erpnext__*` 與 `http://ct.erp`。
  ERPNext 已由往來與物料模組取代（2026-09），停用步驟見規格
  `docs/superpowers/specs/2026-09-12-ai-native-erp-design.md` 第七節。

- **專案模組重建（後端）**：ERPNext 停用後專案進度回到自己的系統。四張表 `projects` /
  `project_members` / `milestones` / `tasks`（migration 028），`/api/projects` 提供清單、明細、成員、
  里程碑、任務與 dashboard 摘要。進度百分比與逾期里程碑都是查詢時算，不存欄位；逾期要到期日已過、
  里程碑未完成、且所屬專案還在進行中。讀取只要有 `project-management` 權限，建立與刪除限管理員，
  編輯限管理員或該專案成員。畫面在新前端 ctos-web，進行中。
- **排程結果推播**：動態排程跑完可把結果推回 LINE / Telegram（`executor_config.notify` 設定目標，沒設就不推），失敗訊息帶連續失敗次數（`scheduled_tasks.consecutive_failures`，成功歸零）。推播失敗只記 warning，不影響排程結果。Skill Script 模式也補寫 `ai_logs`。
- **AI 管理寫入端點與 Socket.IO 補後端權限**：prompts 的 `POST`/`PUT`/`DELETE` 套
  `require_app_permission("prompt-editor")`，agents 的 `POST`/`PUT`/`DELETE` 與 `POST /api/ai/test` 套
  `require_app_permission("agent-settings")`；這兩個 app 權限改為**預設關閉、由管理員逐人開放**
  （`ai_prompts` 與 `ai_agents` 是全域表，一個人改就影響所有人），**GET 不受影響**。
  Socket.IO 連線改為必須以 `auth.token` 帶 token（不收 query string），驗不過拒絕連線；
  之後各事件一律用連線身分，AI 對話、終端機、訊息中心都不再相信 client 送來的 `user_id`，
  跑 AI 與開終端機還會在進入時重新解析一次 token。與 AI Log 同樣是既有的客戶端防護缺口
  （前端擋點擊、後端沒擋），不是新功能；部署後舊桌面要重新整理頁面才會帶新程式。
- **AI Log 端點補後端權限**：`/api/ai/logs`、`/api/ai/logs/stats`、`/api/ai/logs/{id}` 三個端點補上
  `require_app_permission("ai-log")`，`ai-log` 預設權限改為關閉、由管理員逐人開放。舊桌面原本靠前端
  `openApp` 擋住點擊，後端端點從未套用權限檢查；新前端沒有那道客戶端防護，問題因此浮上檯面，修法
  是把防護移到後端。這是既有的客戶端防護缺口，不是新功能。
- **三種登入方式**：登入分 auto（預設，行為同舊版）、NAS 帳號（SMB 驗證，自動建帳號）、平台帳號（管理員建立、只驗密碼）三種方式。平台帳號可綁定 NAS 帳號與 LINE。`users.nas_username` 為綁定欄位。
- **CORS_EXTRA_ORIGINS**：給獨立部署的新前端（os.ching-tech.com）用。
- **分享管理（`share-manager`）改預設關閉**：`POST /api/share`（建立分享連結）原本只要登入即可，
  未套用 app 權限檢查；`share-manager` 也一直預設開放，等於任何已登入使用者都能把公司整理過的
  global 知識條目或專案文件變成不需要帳號就打得開的公開連結（issue #217：「內部讀得到」不該等於
  「可以發到網路上」）。修法是把 `share-manager` 預設改關閉、由管理員逐人開放，並讓建立端點套上
  `require_app_permission("share-manager")`（與 MCP 工具的 `create_share_link` 同一道判斷）。
  列出／撤銷自己的連結維持只要登入即可，權限被收回也能撤掉已建立的連結。詳見
  [docs/security.md](docs/security.md) 的「App 功能權限」與「公開分享連結」節。

### 2026-03

- **Intent Guard（意圖守門員）**：輕量前置過濾機制，使用 Haiku 在主 Agent 之前快速判斷用戶意圖。支援 allow/reject/direct 三種判定，各產業模組可透過 Agent settings 自訂過濾規則。全域開關 `INTENT_GUARD_ENABLED` + Agent 級雙重控制。
- **月度 Token 用量上限**：按用戶限制受限模式的月度 token 消耗（`monthly_token_limit`），防止單一用戶消耗整月預算。已綁定用戶記錄但不限制。
- **黑名單機制**：管理員可在 Bot 管理介面手動封鎖/解封用戶。封鎖用戶的訊息靜默忽略，不進入 AI 處理。前端新增「黑名單」tab。
- **GitHub + Asana MCP 整合**：Bot Agent 可直接操作 GitHub Issues/PR 和 Asana 看板任務。

### 2026-02

- **Bot 多模式平台**：未綁定用戶可選擇 `restricted` 模式（受限 AI 對話）或 `reject` 模式（拒絕並提示綁定），透過 `BOT_UNBOUND_USER_POLICY` 環境變數控制。受限模式支援頻率限制（`BOT_RATE_LIMIT_HOURLY` / `BOT_RATE_LIMIT_DAILY`）。所有面向用戶的文字（歡迎訊息、綁定提示、超限訊息、免責聲明、錯誤訊息）皆可透過 `bot-restricted` Agent 的 `settings` JSONB 欄位自訂，方便不同部署場景使用。
- **統一斜線指令**：LINE 和 Telegram 共用 CommandRouter 框架，統一 `/start`、`/help`、`/reset`、`/debug`、`/agent` 指令。支援透過 `BOT_CMD_DISABLED` 環境變數停用特定指令。`/help` 動態列出可用指令（依平台、角色、啟用狀態過濾）。
- **管理員診斷指令**：`/debug` 指令讓管理員透過 AI Agent（bot-debug）分析系統日誌，快速定位問題。
- **Agent 切換指令**：`/agent` 指令讓管理員在群組或個人對話中切換 AI Agent，每個群組/個人獨立偏好，支援名稱和編號切換。`/agent restricted` 可設定群組中未綁定用戶使用的受限模式 Agent。
- **LINE 歡迎訊息**：用戶加好友（FollowEvent）時自動推送歡迎訊息，引導帳號綁定。
- **背景研究功能**：research-skill 支援 Brave Search API，研究產出品質提升，並新增 stale timeout 防護。
- **多產業模組化**：`ENABLED_MODULES`（預設 `*`）控制後端路由、MCP 工具、排程任務與前端 App 顯示。
- **Skill contributes**：`SKILL.md` 支援 `contributes`（app / mcp_tools / scheduler）宣告，Hub 搜尋同時支援 ClawHub 與 SkillHub。

## 快速開始

### 需求

#### 必要工具

| 工具 | 最低版本 | 用途 |
|------|---------|------|
| Python | 3.11+ | 後端執行環境 |
| uv | latest | Python 套件管理 |
| Node.js (nvm) | 20+ | 前端建置、Marp CLI |
| npm | (隨 Node.js) | 前端套件管理 |
| Docker | latest | PostgreSQL、code-server 容器 |
| Docker Compose | v2+ | 容器編排 |
| Git | latest | 版本控制 |
| gh (GitHub CLI) | latest | GitHub 操作（可選但建議） |

#### 系統套件（Ubuntu/Debian）

| 套件 | 用途 |
|------|------|
| `cifs-utils` | NAS CIFS/SMB 掛載 |
| `smbclient` | NAS 檔案存取 |
| `ripgrep` | 快速全文搜尋 |
| `psmisc` | `fuser` 指令（端口檢查） |

#### 安裝指令

```bash
# 1. 系統套件
sudo apt update && sudo apt install -y git cifs-utils smbclient ripgrep psmisc

# 2. uv (Python 套件管理)
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. Node.js (透過 nvm)
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
source ~/.bashrc
nvm install 24  # 或 nvm install --lts

# 4. Docker & Docker Compose
# 參考官方文件：https://docs.docker.com/engine/install/ubuntu/
# 安裝後將使用者加入 docker 群組：
sudo usermod -aG docker $USER

# 5. GitHub CLI（可選）
# 參考：https://cli.github.com/
# 或下載二進位檔安裝到 ~/.local/bin

# 6. Claude Code (Line Bot AI 功能)
curl -fsSL https://claude.ai/install.sh | bash

# 7. Marp CLI (HTML 簡報生成，可選)
cd backend && npm install @marp-team/marp-cli && cd ..

# 8. Nanobanana MCP (AI 圖片生成，可選)
# 需要 Gemini API Key: https://aistudio.google.com/apikey
curl -fsSL https://raw.githubusercontent.com/yazelin/nanobanana/main/install.sh | bash
```

#### 環境變數設定

```bash
# 複製範本並填入實際值
cp .env.example .env
```

必要的環境變數：
- `DB_PASSWORD` - 資料庫密碼
- `NAS_USER` / `NAS_PASSWORD` - NAS 服務帳號
- `LINE_CHANNEL_SECRET` / `LINE_CHANNEL_ACCESS_TOKEN` - Line Bot（如需使用）

常用可選環境變數：
- `ENABLED_MODULES` - 啟用模組清單（`*` 全開，或如 `core,knowledge-base,file-manager`）
- `JINN_STATUS_FILE` - Jinn 工作狀態快照檔路徑（預設 `~/jinn/status/status.json`）
- `SKILLHUB_ENABLED` - 啟用 SkillHub 來源（`true`/`false`）

### 啟動服務

```bash
# 1. 啟動資料庫
cd docker
docker compose up -d

# 2. 安裝後端依賴並執行 migration
cd backend
uv sync
uv run alembic upgrade head

# 3. 啟動後端服務
uv run uvicorn ching_tech_os.main:socket_app --host 0.0.0.0 --port 8088

# 4. 啟動前端（另開終端）
cd frontend
python3 -m http.server 8080
# 或使用 npx serve frontend
```

然後開啟瀏覽器訪問 `http://localhost:8080`

### 登入說明

系統支援兩種認證方式：

1. **CTOS 本地密碼認證**（優先）：使用者在系統中設有密碼時，以帳號密碼登入
2. **NAS SMB 認證**（備用）：使用者無本地密碼時，透過 NAS SMB 驗證帳號密碼

> **預設管理員帳號**：系統透過 migration 建立預設管理員 `ct`（密碼 `36274806`），首次登入需變更密碼。管理員可在「使用者管理」中建立其他帳號。

## 技術架構

### 前端
- 純 HTML5 / CSS3 / JavaScript（Vanilla JS）
- IIFE 模組化封裝
- CSS Custom Properties 設計系統
- CDN 套件：marked (Markdown)、socket.io、xterm.js (終端機)、highlight.js (語法高亮)

### 後端
- Python FastAPI + Pydantic
- asyncpg (PostgreSQL 非同步驅動)
- Socket.IO (終端機、AI 即時通訊)
- SMB/CIFS (NAS 檔案存取)
- Alembic (資料庫 migration)
- Line Bot SDK v3 (Line Messaging API)
- python-telegram-bot 22.x (Telegram Bot API)
- Claude CLI (AI 對話處理)
- MCP Server (AI 工具整合)
- AI Skills 系統 (Script-first / MCP-first 路由，native base/file-manager 已 script-first)

### 基礎設施
- PostgreSQL 16 (Docker: postgres:16-alpine)
- code-server (Docker: codercom/code-server)
- NAS 檔案儲存 (SMB/CIFS)

## 專案結構

```
ching-tech-os/
├── frontend/
│   ├── index.html          # 桌面主頁
│   ├── login.html          # 登入頁面
│   ├── css/                # 樣式檔案
│   ├── js/                 # JavaScript 模組
│   └── assets/             # 圖片、圖示
├── backend/
│   ├── src/ching_tech_os/  # FastAPI 應用程式
│   ├── migrations/         # Alembic migrations
│   └── pyproject.toml
├── docker/
│   └── docker-compose.yml  # PostgreSQL、code-server
├── cli/                    # ctos CLI（知識庫/圖書館遠端存取）
├── data/
│   └── knowledge/          # 知識庫資料
├── docs/                   # 技術文件
│   ├── backend.md          # 後端開發指南
│   ├── database-design.md  # 資料庫設計
│   ├── ai-agent-design.md  # AI Agent 設計
│   └── ...
└── openspec/               # 規格與變更管理
    ├── project.md          # 專案規範
    ├── specs/              # 功能規格
    └── changes/            # 變更提案
```

## Dev Tools（同事遠端開發）

讓團隊成員在自己的開發機（含 Windows）上讀取 CTOS 資料並參與開發：

| 工具 | 說明 |
|------|------|
| [cli/](cli/README.md) | `ctos` CLI — 登入一次換發長效 API token，遠端讀知識庫（`ctos kb get kb-182`）與圖書館（`ctos lib ls`） |
| [.claude/skills/ctos-kb](.claude/skills/ctos-kb/SKILL.md) | Claude Code skill — 讓 Claude 自動用 ctos CLI 查知識庫，clone repo 即生效 |
| `Authorization: Bearer ctos_pat_xxx` | 長效 API token（PAT）機制，詳見 [docs/backend.md](docs/backend.md) 的 API Token 章節 |

```bash
# 同事機器上的最小設定
uv tool install "git+https://github.com/yazelin/ching-tech-os.git#subdirectory=cli"
ctos login --url https://ching-tech.ddns.net/ctos
ctos kb search "關鍵字"
```

## 文件

### 開發指南

| 文件 | 說明 |
|------|------|
| [docs/backend.md](docs/backend.md) | 後端開發指南、API 參考 |
| [docs/frontend.md](docs/frontend.md) | 前端開發指南、IIFE 模組 |
| [docs/design-system.md](docs/design-system.md) | CSS 設計系統、變數參考 |
| [docs/testing-ci.md](docs/testing-ci.md) | 開發機安裝、測試流程與 CI 規範 |

### 架構設計

| 文件 | 說明 |
|------|------|
| [docs/database-design.md](docs/database-design.md) | 資料庫設計、Alembic Migration |
| [docs/ai-agent-design.md](docs/ai-agent-design.md) | AI Agent 架構設計 |
| [docs/ai-management.md](docs/ai-management.md) | AI 管理系統（Agent、Prompt、Log） |
| [docs/realtime.md](docs/realtime.md) | Socket.IO 即時通訊、終端機 PTY |
| [docs/smb-nas-architecture.md](docs/smb-nas-architecture.md) | SMB/NAS 檔案系統架構 |
| [docs/file-manager.md](docs/file-manager.md) | 檔案管理器設計 |
| [docs/linebot.md](docs/linebot.md) | Line Bot 整合設計 |
| [docs/telegram-bot.md](docs/telegram-bot.md) | Telegram Bot 整合設計 |
| [docs/mcp-server.md](docs/mcp-server.md) | MCP Server（AI 工具） |
| [docs/mcp-tool-access-matrix.md](docs/mcp-tool-access-matrix.md) | MCP 工具存取矩陣（未綁定者能碰到什麼，程式產生） |

### 部署與安全

| 文件 | 說明 |
|------|------|
| [docs/docker.md](docs/docker.md) | Docker 服務設定 |
| [docs/security.md](docs/security.md) | 認證、Session、登入追蹤 |

### 規範

| 文件 | 說明 |
|------|------|
| [design/brand.md](design/brand.md) | 品牌與色彩指南 |
| [openspec/project.md](openspec/project.md) | 專案規範與慣例 |

## API 文件

啟動後端後，訪問：
- Swagger UI: http://localhost:8088/docs
- ReDoc: http://localhost:8088/redoc

## 授權

MIT License

Copyright (c) 2024-2026 擎添工業 Ching Tech Industrial Co., Ltd.
