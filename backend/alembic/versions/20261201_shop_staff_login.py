"""Shop staff sign-in: registered mobiles and texted codes."""
import sqlalchemy as sa
from alembic import op

revision = "20261201_shop_staff_login"
down_revision = "20261104_chadstone_comp"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "shopstaffphone",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phone", sa.String(40), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("tenant_id", "phone", name="uq_shopstaffphone_tenant_phone"),
    )
    op.create_index("ix_shopstaffphone_tenant_id", "shopstaffphone", ["tenant_id"])
    op.create_index("ix_shopstaffphone_phone", "shopstaffphone", ["phone"])
    op.create_table(
        "shopstaffotp",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
        sa.Column("staff_phone_id", sa.Uuid(), sa.ForeignKey("shopstaffphone.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_shopstaffotp_tenant_id", "shopstaffotp", ["tenant_id"])
    op.create_index("ix_shopstaffotp_staff_phone_id", "shopstaffotp", ["staff_phone_id"])


    op.create_table(
        "shopstaffjoinrequest",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phone", sa.String(40), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("decided_by", sa.String(300), nullable=True),
    )
    op.create_index("ix_shopstaffjoinrequest_tenant_id", "shopstaffjoinrequest", ["tenant_id"])
    op.create_index("ix_shopstaffjoinrequest_phone", "shopstaffjoinrequest", ["phone"])
    op.create_index("ix_shopstaffjoinrequest_status", "shopstaffjoinrequest", ["status"])
    op.create_table(
        "shopstaffjoinapprover",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("shopstaffjoinrequest.id", ondelete="CASCADE"), nullable=False),
        sa.Column("staff_phone_id", sa.Uuid(), sa.ForeignKey("shopstaffphone.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
    )
    op.create_index("ix_shopstaffjoinapprover_tenant_id", "shopstaffjoinapprover", ["tenant_id"])
    op.create_index("ix_shopstaffjoinapprover_request_id", "shopstaffjoinapprover", ["request_id"])
    op.create_index("ix_shopstaffjoinapprover_token", "shopstaffjoinapprover", ["token"], unique=True)


def downgrade():
    op.drop_table("shopstaffjoinapprover")
    op.drop_table("shopstaffjoinrequest")
    op.drop_table("shopstaffotp")
    op.drop_table("shopstaffphone")
