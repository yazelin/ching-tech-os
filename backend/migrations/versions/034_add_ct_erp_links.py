"""新增 ct_erp_links 表（CTOS 使用者綁定的 ct-erp 帳號）

每個 CTOS 使用者最多一條：綁定時拿 ct-erp 帳密換一枚 ct-erp 發的 ctos token，
這裡只存加密後的 token（`utils/crypto.encrypt_credential`），密碼不存。
LINE／Telegram 私訊問 ERP 的事時，`ask_ct_erp` 用這枚 token 替本人問 ct-erp 的小擎。

規格：docs/superpowers/specs/2026-12-11-jinn-ct-erp-link-design.md

Revision ID: 034
"""

from alembic import op
import sqlalchemy as sa

revision = "034"
down_revision = "033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ct_erp_links",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("erp_username", sa.Text(), nullable=False),
        sa.Column("erp_display_name", sa.Text(), nullable=False),
        # AES-256-GCM 加密後的 ct-erp token（原文不落地）
        sa.Column("token_encrypted", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=True),
        # 續問用：同一個人 30 分鐘內再問就沿用 ct-erp 那邊同一個對話
        sa.Column("erp_chat_id", sa.Integer(), nullable=True),
        sa.Column("erp_chat_used_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "linked_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("last_used_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ct_erp_links")
