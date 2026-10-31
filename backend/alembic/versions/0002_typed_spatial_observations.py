"""Add provider registry and typed observation tables with geographic points."""
from alembic import op
from sqlalchemy import text

from app.database import Base
from app import models  # noqa: F401

revision = "0002_typed_spatial_observations"
down_revision = "0001_observation_store"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
    Base.metadata.create_all(bind=bind, tables=[
        Base.metadata.tables[name] for name in (
            "data_providers", "weather_observations", "radar_observations",
            "satellite_observations", "lightning_observations", "nwp_observations",
        )
    ])
    if bind.dialect.name == "postgresql":
        for table in ("weather_observations", "radar_observations", "satellite_observations", "lightning_observations", "nwp_observations"):
            op.create_index(f"ix_{table}_location_gist", table, ["location"], postgresql_using="gist")


def downgrade() -> None:
    bind = op.get_bind()
    for name in (
        "nwp_observations", "lightning_observations", "satellite_observations",
        "radar_observations", "weather_observations", "data_providers",
    ):
        Base.metadata.tables[name].drop(bind=bind, checkfirst=True)
