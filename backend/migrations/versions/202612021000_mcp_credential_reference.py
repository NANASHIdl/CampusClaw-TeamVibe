"""replace stored MCP tokens with environment credential references

Revision ID: 202612021000
Revises: 202612011200
Create Date: 2026-12-02

Rollback recreates an empty token column. Operators re-enter credentials in local deployment config.
"""

import sqlalchemy as sa
from alembic import op

revision = "202612021000"
down_revision = "202612011200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mcp_servers",
        sa.Column("credential_ref", sa.String(length=100), server_default="", nullable=False),
    )
    table = sa.table(
        "mcp_servers", sa.column("id"), sa.column("auth_token"), sa.column("connected")
    )
    tools = sa.table("mcp_tools", sa.column("server_id"))
    affected = sa.select(table.c.id).where(table.c.auth_token != "")
    op.execute(tools.delete().where(tools.c.server_id.in_(affected)))
    op.execute(table.update().where(table.c.auth_token != "").values(connected=False))
    op.drop_column("mcp_servers", "auth_token")


def downgrade() -> None:
    op.add_column(
        "mcp_servers",
        sa.Column("auth_token", sa.Text(), server_default="", nullable=False),
    )
    op.alter_column("mcp_servers", "auth_token", server_default=None)
    op.drop_column("mcp_servers", "credential_ref")
