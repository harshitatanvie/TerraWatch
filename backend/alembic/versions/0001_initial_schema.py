"""Initial TerraWatch schema with PostGIS support on PostgreSQL.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

from app.database.base import Base
import app.models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        op.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))

    Base.metadata.create_all(bind=bind)

    if dialect == "postgresql":
        # Add native PostGIS geometry columns and GiST spatial indexes for spatial SQL queries
        spatial_tables = [
            ("land_parcels", "geom", "Geometry", 4326),
            ("restricted_zones", "geom", "Geometry", 4326),
            ("detected_buildings", "geom", "Geometry", 4326),
        ]
        for table_name, col_name, geom_type, srid in spatial_tables:
            op.execute(
                text(
                    f"ALTER TABLE {table_name} "
                    f"ADD COLUMN IF NOT EXISTS {col_name} geometry({geom_type}, {srid})"
                )
            )
            op.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS ix_{table_name}_{col_name}_gist "
                    f"ON {table_name} USING GIST ({col_name})"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
