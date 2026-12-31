# MCP Server 說明

擎添工業 OS 的 MCP (Model Context Protocol) Server，使用 FastMCP 實作。

## 概述

MCP Server 提供一組 AI 工具，可供：
- Claude Code CLI（透過 stdio 模式）
- Line Bot AI 助理（直接呼叫）
- 其他 MCP 客戶端

## 近期重點（2026-03）

- MCP 工具已完成**模組化重構**：從單一 `mcp_server.py` 拆分為 `services/mcp/` 子模組，依功能分類為獨立檔案。
- 工具改為**條件載入**：`core` 工具（memory、message）永遠載入，其餘依 `ENABLED_MODULES` 判斷是否註冊。
- Skill 可透過 `contributes.mcp_tools` 動態掛入工具模組，不需改核心 static import。
- Extends 模組（如 `law`）也可透過 `contributes.yaml` 的 `mcp_tools` 欄位提供 in-process MCP 工具。
- Skills 路由策略預設為 `script-first`：優先執行 `run_skill_script`，必要時才走 MCP fallback。

## 權限與身分

每支工具的 app 權限、未綁定 CTOS 帳號時可否呼叫、是否寫入、身分從哪裡來，
看 [MCP 工具存取矩陣](mcp-tool-access-matrix.md)（由
`backend/scripts/gen_tool_access_matrix.py` 從程式內省產生，測試比對逐字相同；
改了工具或 registry 記得重跑）。背景與三道關卡見
[security.md](security.md#bot-對外開放未綁定者的工具範圍)。

## 設定

### Claude Code CLI

在專案根目錄的 `.mcp.json` 設定：

```json
{
  "mcpServers": {
    "ching-tech-os": {
      "command": "/home/ct/SDD/ching-tech-os/backend/.venv/bin/python",
      "args": ["-m", "ching_tech_os.mcp_cli"]
    }
  }
}
```

### 手動執行

```bash
cd backend
uv run python -m ching_tech_os.mcp_cli
```

## 架構說明

### 檔案結構

```
backend/src/ching_tech_os/
├── mcp_cli.py                  # CLI 入口點（stdio 模式）
└── services/
    ├── mcp_server.py           # 向後相容模組（re-export，過渡期保留）
    └── mcp/                    # MCP 工具模組（模組化架構）
        ├── __init__.py               # 模組入口：載入 core 工具、條件載入其他模組
        ├── server.py                 # FastMCP 實例、共用輔助函數、工具存取介面
        ├── ct_erp_tools.py           # ask_ct_erp：ERP／專案問題轉問 ct-erp 的小擎
        ├── knowledge_tools.py        # 知識庫工具（搜尋、新增、附件等）
        ├── media_tools.py            # 媒體工具（下載網路圖片/檔案、PDF 轉圖片）
        ├── memory_tools.py           # 自訂記憶工具（core，永遠載入）
        ├── message_tools.py          # 訊息相關工具（core，永遠載入）
        ├── nas_tools.py              # NAS 檔案工具（搜尋、讀取、發送、圖書館）
        ├── presentation_tools.py     # 簡報/文件生成、列印工具
        ├── project_tools.py          # 專案模組工具（2026-12-11 起對 AI 停用，改問 ct-erp）
        ├── scheduler_tools.py        # 排程管理工具
        ├── share_tools.py            # 分享連結工具
        ├── skill_script_tools.py     # AI Skills 腳本執行
        ├── voice_tools.py            # 語音合成工具（text_to_speech）
        └── web_tools.py              # 網頁擷取工具（browse_webpage）
```

### 模組載入機制

`__init__.py` 控制工具的載入流程：

1. **Core 工具**（永遠載入）：`memory_tools`、`message_tools`
2. **條件載入**（依 `ENABLED_MODULES`）：透過 `modules.py` 的 `mcp_module` 欄位指定，如 `knowledge_tools`、`nas_tools` 等
3. **無條件載入**：`voice_tools`、`web_tools`（獨立於模組系統，載入失敗不影響其他工具）
4. **Skill MCP 工具**：Skill 透過 `contributes.yaml` 的 `mcp_tools` 欄位提供工具模組，動態載入
5. **Extends MCP 工具**：Extends 模組（如 `law`）透過 `contributes.yaml` 的 `mcp_tools` 欄位提供 in-process 工具，由 `load_extends_mcp_tools()` 載入

### 向後相容

`services/mcp_server.py` 為過渡期保留的相容模組，所有 API 都 re-export 自 `services/mcp/`。新程式碼應直接 `from services.mcp import ...`。

### 工具定義方式

各工具檔案 import `server.py` 的共用 `mcp` 實例，使用 FastMCP decorator 註冊工具：

```python
from .server import mcp, ensure_db_connection, check_mcp_tool_permission

@mcp.tool()
async def my_tool(param1: str, param2: int = 10) -> str:
    """
    工具說明

    Args:
        param1: 參數1說明
        param2: 參數2說明，預設 10
    """
    await ensure_db_connection()
    # ...
    return "結果"
```

Schema 會自動從 type hints 和 docstring 生成。

### 共用輔助函數（server.py）

| 函數 | 用途 |
|------|------|
| `ensure_db_connection()` | 確保資料庫連線池已初始化（懶初始化） |
| `resolve_ctos_user_id(ctos_user_id)` | 解析使用者 ID，fallback 讀取 `CTOS_USER_ID` 環境變數 |
| `resolve_agent_allowed_shared_sources()` | 從環境變數讀取 Agent 允許的 NAS shared 來源限制 |
| `resolve_agent_allowed_library_paths()` | 從環境變數讀取 Agent 允許的 library 子路徑限制 |
| `check_mcp_tool_permission(tool_name, ctos_user_id)` | 檢查使用者的工具權限 |
| `check_project_member_permission(project_id, user_id)` | 檢查使用者是否為專案成員 |
| `to_taipei_time(dt)` | 將 datetime 轉換為台北時區 (UTC+8) |

### 工具存取介面

`server.py` 提供以下函數供其他服務使用（如 Line Bot AI、Telegram Bot）：

- `get_mcp_tools()` - 取得工具定義列表（符合 Claude API 格式）
- `get_mcp_tool_names(exclude_group_only)` - 取得工具名稱列表
- `execute_tool(tool_name, arguments)` - 執行工具

這讓 Bot AI 和其他服務可以直接呼叫工具，無需透過 MCP 協議。

## 可用工具

### 知識庫（knowledge_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `search_knowledge` | 搜尋知識庫 | `query`（必填）, `project`, `category`, `limit`, `line_user_id`, `ctos_user_id` |
| `get_knowledge_item` | 取得知識庫文件完整內容 | `kb_id`（必填）, `ctos_user_id` |
| `update_knowledge_item` | 更新知識庫文件 | `kb_id`（必填）, `title`, `content`, `category`, `scope`, `topics`, `projects`, `roles`, `level`, `type`, `ctos_user_id` |
| `delete_knowledge_item` | 刪除知識庫文件 | `kb_id`（必填） |
| `add_note` | 新增筆記到知識庫 | `title`（必填）, `content`（必填）, `category`, `topics`, `project`, `line_group_id`, `line_user_id`, `ctos_user_id` |
| `add_note_with_attachments` | 新增筆記並加入附件 | `title`（必填）, `content`（必填）, `attachments`（必填，NAS 路徑列表）, `category`, `topics`, `project`, `line_group_id`, `line_user_id`, `ctos_user_id` |

> **知識庫 Scope 自動判定**：`add_note` 和 `add_note_with_attachments` 會根據對話來源參數自動設定 scope：
> - `line_user_id` + `ctos_user_id`（已綁定）→ `personal`（個人知識）
> - `line_group_id` + 群組已綁定專案 → `project`（專案知識）
> - 其他情況 → `global`（全域知識）

### 知識庫附件（knowledge_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `add_attachments_to_knowledge` | 為現有知識新增附件 | `kb_id`（必填）, `attachments`（必填，NAS 路徑列表）, `descriptions`, `ctos_user_id` |
| `get_knowledge_attachments` | 取得知識庫附件列表 | `kb_id`（必填）, `ctos_user_id` |
| `update_knowledge_attachment` | 更新附件說明 | `kb_id`（必填）, `attachment_index`（必填）, `description`, `ctos_user_id` |
| `read_knowledge_attachment` | 讀取知識庫附件的文字內容 | `kb_id`（必填）, `attachment_index`（預設 0）, `max_chars`（預設 15000）, `ctos_user_id` |

> **附件內容讀取**：`read_knowledge_attachment` 可讀取 Word/Excel/PowerPoint/PDF 等文件格式的附件內容，方便 AI 分析或回答問題。

### 自訂記憶（memory_tools.py）— Core

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `add_memory` | 新增自訂記憶 | `content`（必填）, `title`（選填，會自動產生）, `line_group_id`, `line_user_id` |
| `get_memories` | 查詢記憶列表 | `line_group_id`, `line_user_id` |
| `update_memory` | 更新記憶 | `memory_id`（必填）, `title`, `content`, `is_active`（啟用/停用） |
| `delete_memory` | 刪除記憶 | `memory_id`（必填） |

> **自訂記憶**：用戶可以設定自訂記憶讓 AI 記住特定指示（如回覆風格、稱呼方式等）。每個群組/用戶的記憶獨立管理，可隨時啟用或停用。

### Line Bot / 訊息（message_tools.py）— Core

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `summarize_chat` | 取得群組聊天記錄（只讀得到連線身分的群組，見 issue #209） | `line_group_id`（必填）, `hours`, `max_messages`, `ctos_user_id`（伺服器注入） |
| `get_message_attachments` | 查詢對話中的附件（同上，限連線身分的群組／個人對話） | `line_user_id`, `line_group_id`, `days`, `file_type`, `limit`, `ctos_user_id`（伺服器注入） |

### NAS 檔案（nas_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `search_nas_files` | 搜尋 NAS 共享檔案 | `keywords`（必填，逗號分隔）, `file_types`（副檔名，如 pdf,xlsx）, `limit`, `ctos_user_id` |
| `get_nas_file_info` | 取得 NAS 檔案詳細資訊 | `file_path`（必填）, `ctos_user_id` |
| `read_document` | 讀取文件內容（Word/Excel/PowerPoint/PDF） | `file_path`（必填）, `max_chars`（預設 50000）, `ctos_user_id` |
| `prepare_file_message` | 準備檔案訊息供 Line Bot 回覆 | `file_path`（必填）, `ctos_user_id` |
| `send_nas_file` | 透過 Bot 發送 NAS 檔案給使用者 | `file_path`（必填）, `line_user_id`, `line_group_id`, `telegram_chat_id`, `ctos_user_id` |
| `list_library_folders` | 瀏覽擎添圖書館的資料夾結構 | `path`（子路徑）, `max_depth`（預設 2）, `ctos_user_id` |
| `archive_to_library` | 將檔案歸檔至擎添圖書館 | `source_path`（必填）, `category`（必填）, `filename`（必填）, `folder`, `ctos_user_id` |

> **文件讀取支援格式**：`read_document` 可讀取 `.docx`、`.xlsx`、`.pptx`、`.pdf` 檔案，將內容轉為純文字供 AI 分析。不支援舊版格式（`.doc`、`.xls`、`.ppt`）和加密文件。

### 分享功能（share_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `create_share_link` | 建立公開分享連結（需 `share-manager` 權限，未綁定拒絕；只能分享自己讀得到的資源） | `resource_type`（必填，knowledge/nas_file）, `resource_id`（必填）, `expires_in`（1h/24h/7d/null）, `ctos_user_id`（伺服器注入） |
| `share_knowledge_attachment` | 分享知識庫附件（.md2ppt/.md2doc） | `kb_id`（必填，如 kb-001）, `attachment_idx`（必填，附件索引從 0 開始）, `expires_in`（1h/24h/7d/null） |

> **密碼保護**：分享連結可設定 4 位數密碼保護，5 次輸入錯誤後將鎖定 30 分鐘。

### 媒體工具（media_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `download_web_image` | 下載網路圖片到本機暫存區（`/tmp/bot-downloaded-images`，不寫 NAS），回傳訊息標記讓系統在回覆中顯示 | `url`（必填）, `ctos_user_id` |
| `download_web_file` | 下載網路檔案到 NAS | `url`（必填）, `filename`, `ctos_user_id` |
| `convert_pdf_to_images` | 將 PDF 轉為圖片 | `pdf_path`（必填）, `pages`（預設 "all"） |

### 簡報/文件生成（presentation_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `generate_presentation` | 生成 PowerPoint 簡報（需 `md2ppt` 權限，未綁定拒絕） | `topic`, `num_slides`, `theme`, `include_images`, `image_source`, `outline_json`, `design_json`, `ctos_user_id`（伺服器注入） |
| `generate_md2ppt` | 產生 MD2PPT 格式簡報（需 `md2ppt` 權限，未綁定拒絕） | `markdown_content`（必填）, `ctos_user_id` |
| `generate_md2doc` | 產生 MD2DOC 格式文件（需 `md2doc` 權限，未綁定拒絕） | `markdown_content`（必填）, `ctos_user_id` |
| `prepare_print_file` | 將虛擬路徑轉換為可列印的絕對路徑（需 `printer` 權限，未綁定拒絕） | `file_path`（必填）, `ctos_user_id` |

#### 基本用法（指定主題）

```python
result = await execute_tool("generate_presentation", {
    "topic": "AI 在製造業的應用",
    "num_slides": 5,
    "theme": "uncover",
    "include_images": True,
    "image_source": "pexels"  # pexels/huggingface/nanobanana
})
```

#### 進階用法（自訂設計）

使用 `design_json` 參數可完全自訂簡報的視覺設計：

```python
design_json = {
    "design": {
        "colors": {
            "background": "#0D1117",      # 深空藍背景
            "title": "#58A6FF",           # 亮藍標題
            "subtitle": "#A371F7",        # 電紫副標題
            "text": "#C9D1D9",            # 淺藍白內文
            "bullet": "#A371F7",          # 項目符號顏色
            "accent": "#A371F7"           # 強調色
        },
        "typography": {
            "title_font": "Noto Sans TC",
            "title_size": 44,
            "title_bold": True,
            "body_font": "Noto Sans TC",
            "body_size": 20
        },
        "layout": {
            "title_align": "left",        # left/center
            "image_position": "right",    # left/right/bottom
            "image_size": "medium"        # small/medium/large
        },
        "decorations": {
            "title_underline": True,
            "title_underline_color": "#A371F7",
            "accent_bar_left": False,
            "page_number": True,
            "page_number_position": "bottom-right"
        }
    },
    "slides": [
        {"type": "title", "title": "主標題", "subtitle": "副標題"},
        {"type": "content", "title": "章節標題", "content": ["重點1", "重點2"], "image_keyword": "technology"}
    ]
}

result = await execute_tool("generate_presentation", {
    "design_json": json.dumps(design_json),
    "include_images": True
})
```

#### MD2PPT/MD2DOC 使用範例

```python
# 產生簡報
result = await execute_tool("generate_md2ppt", {
    "markdown_content": "# AI 解決方案\n\n## 產品特色\n- 智慧分析\n- 自動化流程"
})
# 回傳：分享連結 + 4 位數密碼

# 產生文件
result = await execute_tool("generate_md2doc", {
    "markdown_content": "# 設備操作 SOP\n\n## 開機步驟\n1. 檢查電源..."
})
# 回傳：分享連結 + 4 位數密碼
```

> **與 generate_presentation 的差異**：
> - `generate_presentation`：直接生成 PowerPoint 檔案（使用 Marp）
> - `generate_md2ppt`：產生可線上編輯的 MD2PPT 格式內容，透過分享連結在 MD2PPT 網站編輯後匯出 PPTX
>
> MD2PPT/MD2DOC 的優勢：
> - 可線上即時編輯內容
> - 支援更豐富的排版功能（圖表、雙欄、動畫等）
> - 可匯出為多種格式（PPTX、Word、PDF）

### ERP 與專案：轉問 ct-erp（ct_erp_tools.py）

規格：`docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md`。

| 工具 | 說明 | 參數 |
|------|------|------|
| `ask_ct_erp` | 把使用者的問題轉給 ct-erp 的小擎，用提問者本人在 ct-erp 的權限回答；回傳開頭標明「以下是 ct-erp 小擎查到的結果」 | `question`（必填）, `ctos_user_id`（系統帶入，模型給的不採用） |

- 身分只認伺服器注入的 `CTOS_USER_ID`，沒有注入就回綁定 CTOS 的提示（`TOOLS_REQUIRE_BOUND_USER`）；
  `resolve_ctos_user_id()` 那種「沒注入就用參數」的退路在這支不適用。
- 群組（有 `CTOS_BOT_GROUP_ID`／`CTOS_GROUP_ID`）一律回「ERP 的資料只在私訊回答，請私訊我。」，不打 ct-erp。
- 只有注入 `CTOS_CT_ERP_ALLOWED=1` 的連線能用（`build_bot_mcp_env(private_chat=True)` 的一對一私訊、
  網頁聊天的 `ct_erp_allowed_env()`）。LINE 多人聊天室（room）回請私訊；排程任務沒有旗標，一律拒絕。
- 沒綁 ct-erp → 請他到 CTOS 系統設定綁；ct-erp 回 401 或過期 → 刪本地綁定（只刪 token 沒換過的那列）
  並請他重綁；token 解不開 → 不刪、記錯誤 log、請他通知管理員；逾時或連不上 →
  「ct-erp 的小擎現在沒回應」，不重試。同一個人 30 分鐘內續問沿用 ct-erp 那邊同一個對話。
- 綁定在網頁做（系統設定 →「ct-erp 帳號」，API `/api/ct-erp/link`），CTOS 只存加密後的 ct-erp token。

### 專案模組（project_tools.py）

> **2026-12-11 起對 AI 停用**：專案資料以 ct-erp 為準，這九支不再列給 bot，模型硬叫會回
> `permissions.CT_ERP_RETIRED_TOOL_MESSAGE`（請改用 `ask_ct_erp`）；`skills/project` 也不再載入。
> 程式碼先留，下一步連表一起刪。

規格：`docs/superpowers/specs/2026-09-11-project-module-design.md`。
資料表見 migration 028，service 在 `services/project.py`，REST 在 `api/project.py`。
九支工具都需要 `project-management` 權限。

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `find_project` | 模糊找專案（名稱或客戶） | `query`（必填）, `status`（planning／active／on_hold／completed／cancelled）, `ctos_user_id` |
| `get_project` | 明細＝主檔＋進度＋成員＋里程碑（含 `is_overdue`）＋任務＋綁定群組＋知識條目數 | `project_id` 或 `name`, `ctos_user_id` |
| `list_overdue_milestones` | 逾期里程碑清單（依到期日升冪，最多 20 筆）＋進行中專案數 | `ctos_user_id` |
| `list_tasks` | 任務清單 | `project`（必填）, `status`（todo／doing／done）, `assignee`, `ctos_user_id` |
| `create_task` | 建立任務 | `project`（必填）, `title`（必填）, `assignee`, `milestone`, `due_date`（YYYY-MM-DD）, `ctos_user_id` |
| `update_task` | 更新任務（狀態、負責人、到期日） | `project`（必填）, `task`（標題或 UUID，必填）, `fields`（必填）, `ctos_user_id` |
| `create_milestone` | 建立里程碑 | `project`（必填）, `name`（必填）, `due_date`（必填）, `ctos_user_id` |
| `complete_milestone` | 里程碑標記完成（完成日填今天） | `project`（必填）, `milestone`（必填）, `ctos_user_id` |
| `add_project_member` | 加入專案成員 | `project`（必填）, `user`（username 或顯示名稱，必填）, `ctos_user_id` |

三條與其他工具不同的約定：

1. **寫入要是專案成員**：`create_task`／`update_task`／`create_milestone`／
   `complete_milestone`／`add_project_member` 會做 `api/project.py` 的
   `require_project_editor` 等價檢查——admin 一律過，否則必須是該專案成員，
   不是就回 `{"ok": false, "error": "只有專案成員能編輯"}`。沒綁 CTOS 帳號
   （`ctos_user_id` 是 `None`）一律擋。讀取只看工具權限，與 REST 一致。
2. **建立專案不開放給 bot**：開新專案、刪專案是管理員在網頁做的事，
   所以這一組沒有 `create_project`／`delete_project`，prompt 會把人導到
   os.ching-tech.com/projects。
3. **解析到多個候選不猜**：`project`、`task`、`milestone`、`user`／`assignee`
   都吃名稱，完全同名優先、其餘比子字串；不唯一時回
   `{"ok": false, "need_confirmation": true, "candidates": [...]}`（最多三個），
   零命中回 `{"ok": false, "not_found": true}`，工具不丟例外。
   候選被截掉時（命中數超過回傳上限或一頁搜尋上限）會多帶 `"more": true`，
   agent 該請使用者把查詢講具體一點，不要從這三個裡硬挑。
   `update_task` 的 `fields` 會先過 `TaskUpdate` 驗證（`fields` 可以用
   `assignee`／`milestone` 給名稱，會先解析成 `assignee_id`／`milestone_id`；
   送 `{"assignee": null}` 是拿掉負責人、`{"milestone": null}` 是脫離里程碑），
   狀態不在 todo／doing／done 裡或 NOT NULL 欄位送 `null`，直接回
   `{"ok": false, "error": "欄位不合法（…）"}`，不會變成資料庫例外；
   欄位名稱全部拼錯（模型整批忽略）回
   `{"ok": false, "error": "沒有可更新的欄位（欄位名稱可能拼錯）"}`，不會假裝更新成功。

### 往來與物料（erp_tools.py）

> **2026-12-11 起對 AI 停用**：往來對象、物料、庫存、採購以 ct-erp 為準，這一組工具不再列給 bot，
> 模型硬叫會回 `permissions.CT_ERP_RETIRED_TOOL_MESSAGE`；`skills/erp` 也不再載入。改用 `ask_ct_erp`。

> 這一組取代了原本的 ERPNext MCP 工具（`mcp__erpnext__*`，`extends/erpnext`）。
> Bot prompt、`skills/erp`、`skills/project`、ctos CLI 的 `erp` 子命令與舊桌面
> 都已在 2026-09 切過來；`extends/erpnext` 已於 2026-12-31 移除。

規格：`docs/superpowers/specs/2026-09-12-ai-native-erp-design.md` 第三節。
資料表見 migration 030，service 在 `services/erp.py`、`erp_parties.py`、
`erp_inventory.py`、`erp_purchasing.py`。往來對象工具需要 `vendor-management`
權限，其餘需要 `inventory-management`。

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `find_party` | 模糊找往來對象（名稱、簡稱、別名、聯絡人、電話、統編） | `query`（必填）, `role`（supplier／customer／both）, `ctos_user_id` |
| `get_party` | 完整資料＋聯絡人＋地址＋近期採購單＋相關專案＋知識庫條目數 | `party_id` 或 `name`, `ctos_user_id` |
| `create_party` | 建立往來對象 | `name`（必填）, `short_name`, `is_supplier`, `is_customer`, `tax_id`, `industry`, `payment_terms`, `aliases`, `notes`, `contacts`, `addresses`, `ctos_user_id` |
| `update_party` | 更新主檔 | `party_id` 或 `name`, `fields`（必填）, `ctos_user_id` |
| `add_party_contact` | 新增聯絡人 | `party_id` 或 `party_name`, `name`（必填）, `title`, `phone`, `mobile`, `email`, `is_primary`, `notes`, `ctos_user_id` |
| `add_party_address` | 新增地址 | `party_id` 或 `party_name`, `address`（必填）, `label`, `city`, `is_primary`, `ctos_user_id` |
| `update_party_contact` | 更新聯絡人；`is_primary=true` 會把同一家其他聯絡人降級 | `contact_id`（必填）, `party_id` 或 `party_name`, `fields`（必填）, `ctos_user_id` |
| `delete_party_contact` | 刪除聯絡人；刪掉主要那筆不自動指派新主要 | `contact_id`（必填）, `party_id` 或 `party_name`, `ctos_user_id` |
| `update_party_address` | 更新地址；`is_primary=true` 會把同一家其他地址降級 | `address_id`（必填）, `party_id` 或 `party_name`, `fields`（必填）, `ctos_user_id` |
| `delete_party_address` | 刪除地址；刪掉主要那筆不自動指派新主要 | `address_id`（必填）, `party_id` 或 `party_name`, `ctos_user_id` |
| `merge_parties` | 合併重複主檔（drop 的資料掛到 keep，名稱變別名） | `keep_id`（必填）, `drop_id`（必填）, `ctos_user_id` |
| `summarize_party` | 聚合成一段上下文（不是模型生成） | `party_id` 或 `name`, `ctos_user_id` |
| `extract_party_from_document` | 名片／文件欄位整理成草稿並比對重複主檔 | `file_path`（必填）, `name`（必填）, `short_name`, `tax_id`, `contact_name`, `contact_title`, `phone`, `mobile`, `email`, `address`, `is_supplier`, `is_customer`, `notes`, `ctos_user_id` |
| `find_item` | 模糊找物料（料號、品名、別名、規格） | `query`（必填）, `ctos_user_id` |
| `get_item` | 主檔＋各倉餘額＋最近異動＋預設供應商 | `item_id` 或 `code`, `ctos_user_id` |
| `create_item` | 建立物料 | `code`（必填）, `name`（必填）, `spec`, `unit`, `item_group`, `default_supplier`, `purchase_price`, `lead_days`, `aliases`, `notes`, `ctos_user_id` |
| `update_item` | 更新物料 | `item_id` 或 `code`, `fields`（必填）, `ctos_user_id` |
| `summarize_item` | 聚合庫存、供應商、最近異動 | `item_id` 或 `code`, `ctos_user_id` |
| `get_stock` | 查餘額 | `item`, `warehouse`, `ctos_user_id` |
| `adjust_stock` | 調整庫存（正數入庫、負數出庫） | `item`（必填）, `warehouse`（必填）, `qty_delta`（必填）, `reason`, `note`, `ctos_user_id` |
| `transfer_stock` | 倉別調撥 | `item`（必填）, `from_warehouse`（必填）, `to_warehouse`（必填）, `qty`（必填）, `note`, `ctos_user_id` |
| `create_purchase_order` | 開採購單（單號自動產生） | `supplier`（必填）, `lines`（必填）, `project`, `expected_date`, `notes`, `ctos_user_id` |
| `get_purchase_order` | 採購單明細 | `po`（單號或 UUID，必填）, `ctos_user_id` |
| `list_purchase_orders` | 採購單清單 | `supplier`, `status`, `project`, `since`, `ctos_user_id` |
| `receive_purchase_order` | 收貨入庫 | `po`（必填）, `lines`（`[{line_id, qty}]`，或 `[{item, qty}]`）或 `all`, `warehouse`, `note`, `ctos_user_id` |
| `cancel_purchase_order` | 取消採購單（不是刪除） | `po`（必填）, `reason`, `ctos_user_id` |
| `extract_purchase_order_from_document` | 詢價／報價單欄位整理成草稿並解析供應商與物料 | `file_path`（必填）, `supplier`（必填）, `lines`（必填）, `expected_date`, `project`, `notes`, `ctos_user_id` |

三條與其他工具不同的約定：

1. **回傳是 dict 不是字串**：寫入類工具回傳含 `audit_id`（對應 `erp_audit` 那一筆），
   agent 回覆時要引用。
2. **解析到多個候選不猜**：`supplier`、`item`、`party` 這種吃名稱的參數解析不唯一時，
   回 `{"ok": false, "need_confirmation": true, "candidates": [...]}`，
   零命中回 `{"ok": false, "not_found": true}`，工具不丟例外。
   收貨也一樣：同一張單同一物料有兩行時，`receive_purchase_order` 只給 `item` 會回行候選，
   要用 `lines: [{"line_id": ..., "qty": ...}]` 指定（`line_id` 就是
   `get_purchase_order` 回的行項 `id`）。
   `update_party`／`update_item`／`update_party_contact`／`update_party_address` 的
   `fields` 會先過 `PartyUpdate`／`ItemUpdate`／`PartyContactUpdate`／`PartyAddressUpdate`
   驗證，NOT NULL 欄位送 `null` 直接回 `{"ok": false, "error": "欄位不合法（…）"}`，
   不會變成資料庫例外。
3. **文件擷取不呼叫模型**：`extract_*_from_document` 只把 agent 讀出來的欄位整理成草稿、
   比對重複主檔，擷取由 agent 自己做（AI Log 才看得到過程）。

### 排程管理（scheduler_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `manage_scheduled_task` | 管理動態排程任務（create/update/delete/enable/disable） | `action`（必填）, `name`, `description`, `trigger_type`, `trigger_config`, `executor_type`, `executor_config`, `task_id`, `is_enabled`, `ctos_user_id` |
| `list_scheduled_tasks` | 查詢排程列表（含動態與靜態排程） | `is_enabled`, `include_static`（預設 true）, `ctos_user_id` |

> **排程管理**需要管理員權限（`ctos_user_id` 必須對應管理員帳號）。

### 語音合成（voice_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `text_to_speech` | 將文字轉換為語音檔案 | `text`（必填，上限 500 字）, `ctos_user_id` |

> **使用時機**：使用者用語音訊息發問時，優先使用語音回覆。需要 extends/voice 模組安裝。

### 網頁擷取（web_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `browse_webpage` | 用瀏覽器開啟網頁並擷取渲染後內容 | `url`（必填，僅 HTTPS）, `max_length`（預設 8000）, `timeout`（預設 30000ms）, `ctos_user_id` |

> **適用場景**：JavaScript 渲染的 SPA 網站（如 React、Next.js）。一般靜態網頁請優先使用 WebFetch。

### AI Skills（skill_script_tools.py）

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `run_skill_script` | 執行 Skill 腳本 | `skill`（必填）, `script`（必填）, `input`, `ctos_user_id` |

> **AI Skills 系統**：支援 media-downloader（影片/音訊下載）和 media-transcription（逐字稿轉錄）等 Skill，透過 Script-first 或 MCP-first 路由策略執行。
>
> 目前 native `base`、`file-manager` 也已採 script-first，並以 `script_mcp_fallback` 對應回舊 MCP tool。
> fallback 僅在 script 明確回傳 `fallback_required`（或 `allow_fallback: true`）時觸發；參數驗證錯誤不會 fallback。

### AI 圖片生成（外部 MCP Server）

透過 nanobanana MCP Server（使用 Google Gemini API）提供 AI 圖片生成功能：

| 工具名稱 | 說明 | 參數 |
|----------|------|------|
| `mcp__nanobanana__generate_image` | 根據文字描述生成圖片 | `prompt`（必填，英文描述效果較好）, `files`（參考圖片路徑）, `resolution`（固定 "1K"） |
| `mcp__nanobanana__edit_image` | 編輯/修改現有圖片 | `file`（必填，圖片路徑）, `prompt`（必填，編輯指示）, `resolution`（固定 "1K"） |

> 設定方式請參考 [docs/linebot.md](linebot.md#ai-圖片生成設定)

## 使用範例

### 透過 Claude Code CLI

```bash
# 確保 .mcp.json 已設定
claude "幫我搜尋知識庫中關於水切爐的資料"
claude "找一下甲乙 layout 的 pdf"
claude "畫一隻可愛的貓"  # AI 圖片生成（需設定 nanobanana）
```

Claude 會自動使用對應的 MCP 工具執行操作。

### 透過程式碼呼叫

```python
from ching_tech_os.services.mcp import get_mcp_tools, execute_tool

# 取得工具列表（符合 Claude API 格式）
tools = await get_mcp_tools()

# 執行工具
result = await execute_tool("search_knowledge", {"query": "水切爐"})
print(result)

# 新增筆記
result = await execute_tool("add_note", {
    "title": "會議紀錄",
    "content": "今日討論事項...",
    "category": "meeting"
})
```

## 權限控制

### 機制說明

1. **工具權限**：`check_mcp_tool_permission()` 會根據使用者角色和權限設定，檢查是否允許呼叫特定工具
2. **專案權限**：`check_project_member_permission()` 檢查使用者是否為專案成員
3. **環境變數 Fallback**：`resolve_ctos_user_id()` 在 AI 未傳入 `ctos_user_id` 時，自動讀取 `CTOS_USER_ID` 環境變數
4. **Agent 存取限制**：`resolve_agent_allowed_shared_sources()` 和 `resolve_agent_allowed_library_paths()` 可限制受限 Agent 的檔案存取範圍

### 錯誤訊息

- 未關聯 CTOS 帳號：`APPS_REQUIRE_BOUND_USER` 內的 app 一律拒絕；其餘 app 用 `DEFAULT_APP_PERMISSIONS` 判斷
- 工具已停用：回傳停用訊息
- 權限不足：回傳需要的功能權限名稱

### 未綁定使用者的工具範圍（issue #201）

LINE／Telegram 使用者在完成綁定前（`ctos_user_id is None`），或 `ctos_user_id`
查無帳號（帳號已刪除），`check_mcp_tool_permission()` 不再單純看
`DEFAULT_APP_PERMISSIONS`——`services/permissions.py` 的 `APPS_REQUIRE_BOUND_USER`
會先擋下這幾個 app 的**全部**工具（讀與寫都擋，不做「只讀公開欄位」的折衷）：

| App | 工具範例 | 未綁定會回什麼 |
|---|---|---|
| `project-management` | `get_project`、`list_tasks` | 員工成員清單、任務負責人姓名 |
| `vendor-management` | `find_party`、`get_party` | 外部聯絡人姓名、電話、email |
| `inventory-management` | `get_stock`、`list_purchase_orders` | 庫存與採購資料 |
| `file-manager` | `search_nas_files`、`read_document`、`codex_image_tool` | NAS 共用區（projects／circuits／library）實際檔案內容 |
| `share-manager` | `create_share_link`、`share_knowledge_attachment` | 不需帳號就打得開的公開連結（issue #205） |
| `printer` | `prepare_print_file` | 把檔案推進公司印表機佇列（issue #210） |
| `task-scheduler` | `manage_scheduled_task`、`list_scheduled_tasks` | 之後會自動執行的排程（issue #210） |

被擋時一律回 `permissions.BOUND_USER_REQUIRED_MESSAGE`，內容對齊
`services/bot/identity_router.py` 的實際綁定流程（登入 CTOS 系統 → Bot 管理頁面
→ 點擊「綁定帳號」產生驗證碼 → 把驗證碼傳給機器人完成綁定）。

不在這個集合裡、未綁定仍會放行的：

- **`knowledge-base`**（`search_knowledge` 等）：在條目層級（`knowledge_tools._check_item_access`）
  只放行 `scope=global` 且 `is_public` 的公司整理文件，個人／專案知識查不到，維持現狀。
- **`memory-manager`**（`memory_tools.py`）：這幾支工具不呼叫
  `check_mcp_tool_permission()`，但記憶範圍由伺服器注入的連線身分決定
  （issue #204 的 `resolve_bot_identity()`），未綁定者只動得到自己這條對話的記憶。
  登記在 `TOOLS_INTENTIONALLY_OPEN`（issue #210）。
- **`message_tools.py`**（`summarize_chat`、`get_message_attachments`）：
  `TOOL_APP_MAPPING` 沒有對應 app（基礎功能），但讀取範圍由
  `resolve_conversation_scope()` 限死在連線身分的群組／個人對話（issue #209）；
  沒有注入時要求 CTOS 身分並驗群組關聯。同樣登記在 `TOOLS_INTENTIONALLY_OPEN`。

不做 app 權限檢查的工具**一律要登記在 `permissions.TOOLS_INTENTIONALLY_OPEN`**
（工具名 → 一句理由，issue #210）。沒登記又沒檢查，矩陣測試會紅——
「忘了決定」和「決定要開放」必須分得出來。

## 新增工具

1. 在對應的工具檔案（或建立新檔案）中使用 `@mcp.tool()` 裝飾器定義函數
2. Import `server.py` 的共用元件：`mcp`, `ensure_db_connection`, `check_mcp_tool_permission` 等
3. 使用 type hints 定義參數類型，在 docstring 中描述工具和參數
4. 如果建立新檔案，需在 `modules.py` 的對應模組中設定 `mcp_module` 路徑
5. 如果需要權限控制，加入 `ctos_user_id` 參數並呼叫 `check_mcp_tool_permission()`；
   刻意不做權限檢查的，登記進 `permissions.TOOLS_INTENTIONALLY_OPEN` 並寫一句理由
   （兩者都沒有，矩陣測試會紅）。收 `line_group_id`／`line_user_id` 的工具
   一律先過 `resolve_bot_identity()`
6. 更新 `linebot_agents.py` 中的 prompt（讓 Line Bot AI 知道新工具）
7. 建立新的 migration 更新資料庫中的 prompt
8. 執行 `alembic upgrade head` 套用變更

範例：

```python
from .server import mcp, ensure_db_connection, check_mcp_tool_permission
from ...database import get_connection

@mcp.tool()
async def my_new_tool(
    required_param: str,
    optional_param: int = 5,
    ctos_user_id: int | None = None,
) -> str:
    """
    工具功能說明

    Args:
        required_param: 必填參數說明
        optional_param: 選填參數說明，預設 5
        ctos_user_id: CTOS 用戶 ID
    """
    await ensure_db_connection()

    # 權限檢查（視需要）
    allowed, error_msg = await check_mcp_tool_permission("my_new_tool", ctos_user_id)
    if not allowed:
        return f"❌ {error_msg}"

    async with get_connection() as conn:
        # 執行資料庫查詢
        ...
    return "結果"
```

### Extends 模組提供 MCP 工具

Extends 模組可在 `contributes.yaml` 中指定 `mcp_tools` 欄位，提供 in-process MCP 工具：

```yaml
# extends/my-module/contributes.yaml
mcp_tools: core/mcp_tools.py
```

工具檔案會由 `load_extends_mcp_tools()` 在啟動時動態載入，支援相對 import（如 `from .services import ...`）。
