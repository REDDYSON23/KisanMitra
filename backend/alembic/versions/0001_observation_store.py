"""Create durable observation and source-status tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_observation_store"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("observation_records"):
        op.create_table(
            "observation_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("source_type", sa.String(length=30), nullable=False),
            sa.Column("source", sa.String(length=200), nullable=False),
            sa.Column("observation_timestamp", sa.DateTime(timezone=True), nullable=False),
            sa.Column("latitude", sa.Float(), nullable=False),
            sa.Column("longitude", sa.Float(), nullable=False),
            sa.Column("units", sa.JSON(), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("fingerprint", sa.String(length=64), nullable=False),
            sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("source_type", "fingerprint", name="uq_observation_source_fingerprint"),
        )
    inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes("observation_records")}
    if "ix_observation_source_timestamp" not in indexes:
        op.create_index("ix_observation_source_timestamp", "observation_records", ["source_type", "observation_timestamp"])
    if "ix_observation_coordinates" not in indexes:
        op.create_index("ix_observation_coordinates", "observation_records", ["latitude", "longitude"])
    if not sa.inspect(bind).has_table("provider_status_records"):
        op.create_table(
            "provider_status_records",
            sa.Column("source_type", sa.String(length=30), primary_key=True),
            sa.Column("status", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("provider_status_records")
    op.drop_index("ix_observation_coordinates", table_name="observation_records")
    op.drop_index("ix_observation_source_timestamp", table_name="observation_records")
    op.drop_table("observation_records")
