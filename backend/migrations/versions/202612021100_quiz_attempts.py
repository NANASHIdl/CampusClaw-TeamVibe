"""Store material practice attempts. Downgrade removes the practice table and its data."""

import sqlalchemy as sa
from alembic import op

revision = "202612021100"
down_revision = "202612021000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.CHAR(26), primary_key=True),
        sa.Column(
            "class_id",
            sa.String(26),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "material_id",
            sa.String(26),
            sa.ForeignKey("materials.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.String(26),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(none_as_null=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        if_not_exists=True,
    )
    op.create_index(
        "ix_quiz_attempts_material_id", "quiz_attempts", ["material_id"], if_not_exists=True
    )


def downgrade() -> None:
    op.drop_table("quiz_attempts", if_exists=True)
