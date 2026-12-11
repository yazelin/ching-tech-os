"""應用程式設定

所有敏感設定從環境變數讀取，請確保 .env 檔案正確設定。
"""

import logging
import os
from collections.abc import Collection
from pathlib import Path

from dotenv import load_dotenv

# 載入根目錄的 .env（應用程式設定）
_project_root = Path(__file__).parent.parent.parent.parent
load_dotenv(_project_root / ".env")

logger = logging.getLogger(__name__)


def _get_env(key: str, default: str = "", required: bool = False) -> str:
    """取得環境變數，可設定是否必要"""
    value = os.getenv(key, default)
    if required and not value:
        logger.warning(f"環境變數 {key} 未設定，相關功能可能無法正常運作")
    return value


def _get_env_int(key: str, default: int) -> int:
    """取得整數環境變數"""
    value = os.getenv(key)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        logger.warning(f"環境變數 {key} 不是有效的整數，使用預設值 {default}")
        return default


def _get_env_float_bounded(
    key: str,
    default: float,
    *,
    minimum: float,
    maximum: float,
) -> float:
    """取得有上下限的浮點設定；非法值回到安全預設。"""
    value = os.getenv(key)
    if value is None:
        return default
    try:
        parsed = float(value)
    except ValueError:
        parsed = float("nan")
    if minimum <= parsed <= maximum:
        return parsed
    logger.error(
        "環境變數 %s 必須介於 %s 與 %s；使用安全預設值 %s",
        key,
        minimum,
        maximum,
        default,
    )
    return default


def _get_env_int_bounded(
    key: str,
    default: int,
    *,
    minimum: int,
    maximum: int,
) -> int:
    """取得有上下限的整數設定；非法值回到安全預設。"""
    value = os.getenv(key)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError:
        parsed = minimum - 1
    if minimum <= parsed <= maximum:
        return parsed
    logger.error(
        "環境變數 %s 必須介於 %d 與 %d；使用安全預設值 %d",
        key,
        minimum,
        maximum,
        default,
    )
    return default


def _get_env_bool(key: str, default: bool = False) -> bool:
    """取得布林環境變數"""
    value = os.getenv(key, "").lower()
    if value in ("true", "1", "yes", "on"):
        return True
    if value in ("false", "0", "no", "off"):
        return False
    return default


def _get_env_choice(
    key: str,
    default: str,
    allowed: Collection[str],
) -> str:
    """取得小寫選項設定；非法值明確告警並回到安全預設。"""
    allowed_values = frozenset(str(item).strip().lower() for item in allowed)
    normalized_default = default.strip().lower()
    if normalized_default not in allowed_values:
        raise ValueError(f"{key} 的預設值不在合法選項中")

    value = _get_env(key, normalized_default).strip().lower()
    if value in allowed_values:
        return value

    logger.error(
        "環境變數 %s 的值 %r 無效，合法值為 %s；使用安全預設值 %s",
        key,
        value,
        ", ".join(sorted(allowed_values)),
        normalized_default,
    )
    return normalized_default


def _get_env_lower_set(key: str, default: str = "") -> frozenset[str]:
    """取得逗號分隔、不含空字串的小寫集合。"""
    return frozenset(
        item.strip().lower()
        for item in _get_env(key, default).split(",")
        if item.strip()
    )


AI_PROVIDER_MODES = frozenset({"claude", "codex", "auto"})


def _parse_context_tool_allowlist(value: str) -> dict[str, frozenset[str]]:
    """解析 per-context Codex 額外工具 allowlist。

    格式：``context:mcp__server__tool|mcp__server__tool2,context2:...``。
    任一條目格式錯誤即整份作廢回空（fail-closed，不部分套用）。
    """
    text = value.strip()
    if not text:
        return {}
    parsed: dict[str, frozenset[str]] = {}
    for entry in text.split(","):
        entry = entry.strip()
        if not entry:
            continue
        context, separator, tools_part = entry.partition(":")
        context = context.strip().lower()
        tools = frozenset(
            tool.strip().lower() for tool in tools_part.split("|") if tool.strip()
        )
        valid_tools = all(
            tool.startswith("mcp__") and tool[5:].partition("__")[1] for tool in tools
        )
        if not separator or not context or not tools or not valid_tools:
            logger.error(
                "CODEX_CONTEXT_TOOL_ALLOWLIST 條目格式無效（%r）；整份作廢回到唯讀預設",
                entry,
            )
            return {}
        parsed[context] = parsed.get(context, frozenset()) | tools
    return parsed


def _parse_extra_origins(value: str) -> list[str]:
    """CORS_EXTRA_ORIGINS：逗號分隔，去空白，丟掉空項"""
    return [o.strip() for o in value.split(",") if o.strip()]


class Settings:
    """應用程式設定"""

    # ===================
    # 資料庫設定
    # ===================
    db_host: str = _get_env("DB_HOST", "localhost")
    db_port: int = _get_env_int("DB_PORT", 5432)
    db_user: str = _get_env("DB_USER", "ching_tech")
    db_password: str = _get_env("DB_PASSWORD", required=True)
    db_name: str = _get_env("DB_NAME", "ching_tech_os")

    # ===================
    # NAS 認證
    enable_nas_auth: bool = _get_env_bool("ENABLE_NAS_AUTH", True)

    # NAS 設定（統一設定，各功能共用）
    # ===================
    nas_host: str = _get_env("NAS_HOST", "192.168.11.50")
    nas_port: int = _get_env_int("NAS_PORT", 445)
    smb_connect_timeout: int = _get_env_int("SMB_CONNECT_TIMEOUT", 10)  # SMB 連線逾時（秒）
    nas_user: str = _get_env("NAS_USER", required=True)
    nas_password: str = _get_env("NAS_PASSWORD", required=True)
    nas_share: str = _get_env("NAS_SHARE", "擎添開發")

    # NAS 掛載路徑（系統功能透過此路徑存取 NAS）
    nas_mount_path: str = _get_env("NAS_MOUNT_PATH", "/mnt/nas")
    ctos_mount_path: str = _get_env("CTOS_MOUNT_PATH", "/mnt/nas/ctos")
    projects_mount_path: str = _get_env("PROJECTS_MOUNT_PATH", "/mnt/nas/projects")
    circuits_mount_path: str = _get_env("CIRCUITS_MOUNT_PATH", "/mnt/nas/circuits")
    library_mount_path: str = _get_env("LIBRARY_MOUNT_PATH", "/mnt/nas/library")

    # ct-his 外部資料路徑（展望 HIS DBF 檔案，SMB 掛載或本機目錄）
    cthis_data_path: str = _get_env("CTHIS_DATA_PATH", "/mnt/nas/ctos/external-data/cthis-jfmskin/data")

    # ===================
    # Session 設定
    # ===================
    session_ttl_hours: int = _get_env_int("SESSION_TTL_HOURS", 8)
    session_cleanup_interval_minutes: int = 10

    # ===================
    # AI Provider 路由（預設固定 Claude；Codex 只供 forced/canary 路徑選用）
    # ===================
    ai_provider_mode: str = _get_env_choice(
        "AI_PROVIDER_MODE",
        "claude",
        AI_PROVIDER_MODES,
    )
    ai_provider_canary_contexts: frozenset[str] = _get_env_lower_set(
        "AI_PROVIDER_CANARY_CONTEXTS",
        "internal_admin,internal_test",
    )
    ai_provider_canary_agents: frozenset[str] = _get_env_lower_set(
        "AI_PROVIDER_CANARY_AGENTS",
        "test-agent",
    )
    # Per-context Codex 額外工具 allowlist（預設空 = 純唯讀 fail-closed）
    codex_context_tool_allowlist: dict[str, frozenset[str]] = (
        _parse_context_tool_allowlist(_get_env("CODEX_CONTEXT_TOOL_ALLOWLIST", ""))
    )
    claude_usage_switch_threshold: float = _get_env_float_bounded(
        "CLAUDE_USAGE_SWITCH_THRESHOLD", 0.90, minimum=0.01, maximum=1.0
    )
    claude_usage_recovery_threshold: float = _get_env_float_bounded(
        "CLAUDE_USAGE_RECOVERY_THRESHOLD", 0.85, minimum=0.0, maximum=0.99
    )
    if claude_usage_recovery_threshold >= claude_usage_switch_threshold:
        logger.error("Claude usage recovery threshold 必須小於 switch threshold；使用 0.85/0.90")
        claude_usage_recovery_threshold = 0.85
        claude_usage_switch_threshold = 0.90
    claude_usage_refresh_ttl_seconds: int = _get_env_int_bounded(
        "CLAUDE_USAGE_REFRESH_TTL_SECONDS", 60, minimum=5, maximum=3600
    )
    claude_usage_max_stale_seconds: int = _get_env_int_bounded(
        "CLAUDE_USAGE_MAX_STALE_SECONDS", 300, minimum=10, maximum=86400
    )
    if claude_usage_max_stale_seconds <= claude_usage_refresh_ttl_seconds:
        logger.error("Claude usage max-stale 必須大於 refresh TTL；使用 300/60 秒")
        claude_usage_refresh_ttl_seconds = 60
        claude_usage_max_stale_seconds = 300
    claude_usage_refresh_interval_seconds: int = _get_env_int_bounded(
        "CLAUDE_USAGE_REFRESH_INTERVAL_SECONDS", 60, minimum=5, maximum=3600
    )
    claude_usage_http_timeout_seconds: float = _get_env_float_bounded(
        "CLAUDE_USAGE_HTTP_TIMEOUT_SECONDS", 5.0, minimum=0.1, maximum=30.0
    )
    claude_usage_startup_timeout_seconds: float = _get_env_float_bounded(
        "CLAUDE_USAGE_STARTUP_TIMEOUT_SECONDS", 2.0, minimum=0.1, maximum=10.0
    )
    claude_usage_credentials_path: str = _get_env(
        "CLAUDE_USAGE_CREDENTIALS_PATH",
        str(Path.home() / ".claude/.credentials.json"),
    )
    codex_acp_bin_path: str = _get_env(
        "CODEX_ACP_BIN_PATH",
        str(_project_root / "node_modules/.bin/codex-acp"),
    )
    codex_bin_path: str = _get_env(
        "CODEX_BIN_PATH",
        str(_project_root / "node_modules/.bin/codex"),
    )
    # Codex CLI auth storage；systemd 服務必須用 service user（ct）自己的 ~/.codex，
    # 不得依賴 root credentials 或互動 login
    codex_home: str = _get_env("CODEX_HOME", str(Path.home() / ".codex"))
    codex_model: str = _get_env("CODEX_MODEL", "")
    codex_max_concurrency: int = _get_env_int_bounded(
        "CODEX_MAX_CONCURRENCY", 2, minimum=1, maximum=16
    )
    codex_queue_timeout_seconds: float = _get_env_float_bounded(
        "CODEX_QUEUE_TIMEOUT_SECONDS", 5.0, minimum=0.1, maximum=60.0
    )
    codex_circuit_failure_threshold: int = _get_env_int_bounded(
        "CODEX_CIRCUIT_FAILURE_THRESHOLD", 3, minimum=1, maximum=20
    )
    codex_circuit_cooldown_seconds: float = _get_env_float_bounded(
        "CODEX_CIRCUIT_COOLDOWN_SECONDS", 60.0, minimum=1.0, maximum=3600.0
    )
    codex_stderr_max_bytes: int = _get_env_int_bounded(
        "CODEX_STDERR_MAX_BYTES", 8192, minimum=1024, maximum=65536
    )

    # ===================
    # 路徑設定
    # ===================
    project_root: str = _get_env("PROJECT_ROOT", str(_project_root))
    frontend_dir: str = _get_env("FRONTEND_DIR", "/home/ct/SDD/ching-tech-os/frontend")

    # NAS 路徑（相對於 ctos_mount_path，由 property 組合為本機路徑）
    knowledge_nas_path: str = _get_env("KNOWLEDGE_NAS_PATH", "knowledge")
    project_nas_path: str = _get_env("PROJECT_NAS_PATH", "projects")
    line_files_nas_path: str = _get_env("LINEBOT_NAS_PATH", "linebot/files")

    # 本機路徑
    project_attachments_path: str = _get_env(
        "PROJECT_ATTACHMENTS_PATH",
        "/home/ct/SDD/ching-tech-os/data/projects/attachments"
    )
    knowledge_data_path: str = _get_env(
        "KNOWLEDGE_DATA_PATH",
        "/home/ct/SDD/ching-tech-os/data/knowledge"
    )

    # ===================
    # Skill 系統設定
    # ===================
    # 外部 skill 根目錄（external-first 載入）
    skill_external_root: str = _get_env(
        "SKILL_EXTERNAL_ROOT",
        str(Path.home() / "SDD/external-skills"),
    )
    # extends 子模組目錄（git submodule，優先權介於 external 和 native 之間）
    extends_dir: str = _get_env("EXTENDS_DIR", str(_project_root / "extends"))
    # 工具路由策略：script-first | mcp-first
    skill_route_policy: str = _get_env("SKILL_ROUTE_POLICY", "script-first")
    # script 失敗時是否允許 fallback 到對應 MCP
    skill_script_fallback_enabled: bool = _get_env_bool(
        "SKILL_SCRIPT_FALLBACK_ENABLED",
        True,
    )
    # 啟用模組清單（* = 全部啟用）
    enabled_modules: str = _get_env("ENABLED_MODULES", "*")
    # Jinn 工作狀態快照（jinn-agent host/status-feed.mjs 每分鐘寫一次），
    # 讀取時才 expanduser，讓 .env 裡寫 ~ 開頭的路徑也能用
    jinn_status_file: str = _get_env("JINN_STATUS_FILE", "~/jinn/status/status.json")
    # Brave Search API（金鑰留空時 research-skill 會 fallback 到既有 provider）
    brave_search_api_key: str = _get_env("BRAVE_SEARCH_API_KEY", "")
    # research-skill 背景 Claude 預設模型（建議 claude-opus）
    research_claude_model: str = _get_env("RESEARCH_CLAUDE_MODEL", "claude-opus")
    # research-skill 背景 Claude web tools timeout（秒）
    research_claude_timeout_sec: int = _get_env_int("RESEARCH_CLAUDE_TIMEOUT_SEC", 300)
    # check-research stale 判定分鐘（建議大於 claude timeout + fallback pipeline）
    research_stale_timeout_minutes: int = _get_env_int("RESEARCH_STALE_TIMEOUT_MINUTES", 15)
    # 單次 AI 回合中 nanobanana 工具最多可呼叫次數（0 表示不限制）
    nanobanana_max_calls_per_request: int = _get_env_int("NANOBANANA_MAX_CALLS_PER_REQUEST", 1)

    # ===================
    # Codex Image Service（自架，吃 ChatGPT 訂閱配額；設了就優先於 nanobanana）
    # ===================
    # Bearer key 從 codex-image-service admin 後台「Create API Key」取得（cimg_<random>）
    # 純 text-to-image + image edit 都支援。失敗時自動退到 nanobanana / HF FLUX。
    codex_image_base_url: str = _get_env("CODEX_IMAGE_BASE_URL", "")
    codex_image_api_key: str = _get_env("CODEX_IMAGE_API_KEY", "")
    codex_image_quality: str = _get_env("CODEX_IMAGE_QUALITY", "medium")  # low/medium/high/auto
    # 單次 AI 回合中 codex_image 工具最多可呼叫次數（0 = 不限制）
    codex_image_max_calls_per_request: int = _get_env_int(
        "CODEX_IMAGE_MAX_CALLS_PER_REQUEST", 1
    )

    # ===================
    # Line Bot 設定
    # ===================
    line_channel_secret: str = _get_env("LINE_CHANNEL_SECRET", required=True)
    line_channel_access_token: str = _get_env("LINE_CHANNEL_ACCESS_TOKEN", required=True)

    # Bot 憑證加密金鑰（用於加密 bot_settings 資料）
    bot_secret_key: str = _get_env("BOT_SECRET_KEY", "")

    # Bot 觸發名稱（用於群組 @ 觸發，檢查訊息是否包含 @名稱）
    # 可透過 BOT_TRIGGER_NAMES 環境變數設定（逗號分隔），未設定則使用預設值
    line_bot_trigger_names: list[str] = [
        s.strip()
        for s in _get_env(
            "BOT_TRIGGER_NAMES",
            "ChingTech 擎添工業,ChingTech,擎添,ctos,Jinn,小擎,jinn",
        ).split(",")
        if s.strip()
    ]

    # ===================
    # ct-erp（.6）串接：LINE／Telegram 的 ERP 問題轉問 ct-erp 的小擎
    # ===================
    # ct-erp 後端網址（綁定、轉問都打這裡）
    ct_erp_url: str = _get_env("CT_ERP_URL", "http://192.168.11.6:8000")
    # 轉問小擎一次最多等多久（秒），逾時回「ct-erp 的小擎現在沒回應」，不重試
    ct_erp_ask_timeout_sec: int = _get_env_int("CT_ERP_ASK_TIMEOUT_SEC", 300)

    # ===================
    # Bot 多模式平台設定
    # ===================
    # 未綁定用戶策略：reject（預設，拒絕並提示綁定）/ restricted（走受限模式 Agent）
    bot_unbound_user_policy: str = _get_env("BOT_UNBOUND_USER_POLICY", "reject")
    # 受限模式使用的 AI 模型（控制成本，預設用較輕量的 haiku）
    bot_restricted_model: str = _get_env("BOT_RESTRICTED_MODEL", "haiku")
    # 預設受限模式 Agent 名稱（空字串 = 使用 bot-restricted）
    bot_default_restricted_agent: str = _get_env("BOT_DEFAULT_RESTRICTED_AGENT", "")
    # 已綁定用戶預設 Agent（空字串 = 使用內建 linebot-personal / linebot-group）
    bot_default_personal_agent: str = _get_env("BOT_DEFAULT_PERSONAL_AGENT", "")
    bot_default_group_agent: str = _get_env("BOT_DEFAULT_GROUP_AGENT", "")
    # Debug 模式使用的 AI 模型
    bot_debug_model: str = _get_env("BOT_DEBUG_MODEL", "sonnet")
    # 停用的斜線指令（逗號分隔，大小寫不敏感，如 "debug,start"）
    bot_cmd_disabled: list[str] = [
        s.strip().lower()
        for s in _get_env("BOT_CMD_DISABLED", "").split(",")
        if s.strip()
    ]
    # Intent Guard（意圖守門員）全域開關
    intent_guard_enabled: bool = _get_env_bool("INTENT_GUARD_ENABLED", False)
    # 頻率限制開關（僅在 restricted 模式下生效）
    bot_rate_limit_enabled: bool = _get_env_bool("BOT_RATE_LIMIT_ENABLED", True)
    # 每小時訊息上限（未綁定用戶）
    bot_rate_limit_hourly: int = _get_env_int("BOT_RATE_LIMIT_HOURLY", 20)
    # 每日訊息上限（未綁定用戶）
    bot_rate_limit_daily: int = _get_env_int("BOT_RATE_LIMIT_DAILY", 50)
    # 驗證 hourly <= daily（若設定不合理則修正）
    if bot_rate_limit_hourly > bot_rate_limit_daily:
        logger.warning(
            "BOT_RATE_LIMIT_HOURLY (%d) > BOT_RATE_LIMIT_DAILY (%d)，"
            "將 hourly 限制調整為與 daily 相同",
            bot_rate_limit_hourly,
            bot_rate_limit_daily,
        )
        bot_rate_limit_hourly = bot_rate_limit_daily

    # 圖書館公開資料夾（逗號分隔，未綁定用戶只能看到這些資料夾）
    library_public_folders: list[str] = [
        f.strip()
        for f in _get_env("LIBRARY_PUBLIC_FOLDERS", "產品資料,教育訓練").split(",")
        if f.strip()
    ]

    # ===================
    # Telegram Bot 設定
    # ===================
    telegram_bot_token: str = _get_env("TELEGRAM_BOT_TOKEN", "")
    telegram_webhook_secret: str = _get_env("TELEGRAM_WEBHOOK_SECRET", "")
    telegram_admin_chat_id: str = _get_env("TELEGRAM_ADMIN_CHAT_ID", "")
    telegram_local_api_url: str = _get_env("TELEGRAM_LOCAL_API_URL", "")
    telegram_local_api_data_dir: str = _get_env("TELEGRAM_LOCAL_API_DATA_DIR", "")

    # ===================
    # 公開連結設定
    # ===================
    public_url: str = _get_env("PUBLIC_URL", "https://ching-tech.ddns.net/ctos")

    # ===================
    # MD2PPT/MD2DOC 外部應用程式 URL
    # ===================
    md2ppt_url: str = _get_env("MD2PPT_URL", "https://md-2-ppt-evolution.vercel.app")
    md2doc_url: str = _get_env("MD2DOC_URL", "https://md-2-doc-evolution.vercel.app")

    # ===================
    # CORS 設定
    # ===================
    # credentials=True 時不能用 "*"
    # 額外 origin 由 CORS_EXTRA_ORIGINS 逗號分隔追加（新前端 os.ching-tech.com 走這裡）
    cors_origins: list[str] = [
        "http://localhost:8080",
        "http://localhost:8088",
        "http://0.0.0.0:8080",
        "http://0.0.0.0:8088",
        "http://127.0.0.1:8080",
        "http://127.0.0.1:8088",
        # MD2PPT/MD2DOC 外部應用程式
        "https://md-2-ppt-evolution.vercel.app",
        "https://md-2-doc-evolution.vercel.app",
    ] + _parse_extra_origins(_get_env("CORS_EXTRA_ORIGINS", ""))

    # ===================
    # 相容性屬性（向後相容，使用統一的 NAS 設定）
    # ===================
    @property
    def knowledge_nas_host(self) -> str:
        return self.nas_host

    @property
    def knowledge_nas_share(self) -> str:
        return self.nas_share

    @property
    def knowledge_nas_user(self) -> str:
        return self.nas_user

    @property
    def knowledge_nas_password(self) -> str:
        return self.nas_password

    @property
    def project_nas_host(self) -> str:
        return self.nas_host

    @property
    def project_nas_share(self) -> str:
        return self.nas_share

    @property
    def project_nas_user(self) -> str:
        return self.nas_user

    @property
    def project_nas_password(self) -> str:
        return self.nas_password

    # ===================
    # 本機路徑（透過 NAS 掛載）
    # ===================
    @property
    def knowledge_local_path(self) -> str:
        """知識庫本機路徑（透過 NAS 掛載）"""
        return f"{self.ctos_mount_path}/{self.knowledge_nas_path}"

    @property
    def project_local_path(self) -> str:
        """專案本機路徑（透過 NAS 掛載）"""
        return f"{self.ctos_mount_path}/{self.project_nas_path}"

    @property
    def linebot_local_path(self) -> str:
        """Line Bot 檔案本機路徑（透過 NAS 掛載）"""
        return f"{self.ctos_mount_path}/{self.line_files_nas_path}"

    # ===================
    # 資料庫 URL
    # ===================
    @property
    def database_url(self) -> str:
        """同步 database URL (for Alembic/SQLAlchemy)"""
        return f"postgresql+psycopg://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def async_database_url(self) -> str:
        """非同步 database URL"""
        return f"postgresql+asyncpg://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"


settings = Settings()
