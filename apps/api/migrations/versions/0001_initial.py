"""Initial ParkAI schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None


def upgrade():
    op.create_table("parking", sa.Column("id", sa.String, primary_key=True),
                    sa.Column("data", sa.JSON, nullable=False), sa.Column("plan", sa.JSON, nullable=False))
    op.create_table("space", sa.Column("parking_id", sa.String, sa.ForeignKey("parking.id"), primary_key=True),
                    sa.Column("id", sa.String, primary_key=True), sa.Column("data", sa.JSON, nullable=False))
    op.create_table("vehicle", sa.Column("id", sa.String, primary_key=True),
                    sa.Column("data", sa.JSON, nullable=False))
    op.create_table("replay", sa.Column("id", sa.String, primary_key=True),
                    sa.Column("data", sa.JSON, nullable=False))
    op.create_table("runtime", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("revision", sa.Integer, nullable=False), sa.Column("command_id", sa.Integer, nullable=False),
                    sa.Column("command", sa.JSON, nullable=False), sa.Column("data", sa.JSON, nullable=False))
    op.create_table("occupancy_event", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("run_id", sa.String, sa.ForeignKey("replay.id"), nullable=False),
                    sa.Column("parking_id", sa.String, nullable=False), sa.Column("space_id", sa.String, nullable=False),
                    sa.Column("revision", sa.Integer, nullable=False), sa.Column("processed_at", sa.Float, nullable=False),
                    sa.Column("data", sa.JSON, nullable=False),
                    sa.ForeignKeyConstraint(["parking_id", "space_id"], ["space.parking_id", "space.id"]))


def downgrade():
    for name in ("occupancy_event", "runtime", "replay", "vehicle", "space", "parking"):
        op.drop_table(name)
