from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('item_placements',
    sa.Column('cabinet_item_id', sa.Uuid(), nullable=False),
    sa.Column('location_id', sa.Uuid(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['cabinet_item_id'], ['cabinet_items.id'], name=op.f('fk_item_placements_cabinet_item_id_cabinet_items'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['location_id'], ['storage_locations.id'], name=op.f('fk_item_placements_location_id_storage_locations'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_item_placements'))
    )
    op.create_index(op.f('ix_item_placements_cabinet_item_id'), 'item_placements', ['cabinet_item_id'], unique=False)
    op.create_index(op.f('ix_item_placements_location_id'), 'item_placements', ['location_id'], unique=False)
    op.add_column('devices', sa.Column('location_since', sa.DateTime(timezone=True), nullable=True))
    op.add_column('telemetry', sa.Column('location_id', sa.Uuid(), nullable=True))
    op.create_index('ix_telemetry_location_time', 'telemetry', ['location_id', 'measured_at'], unique=False)
    op.create_foreign_key(op.f('fk_telemetry_location_id_storage_locations'), 'telemetry', 'storage_locations', ['location_id'], ['id'], ondelete='SET NULL')
    op.execute(
        'UPDATE telemetry SET location_id = devices.location_id '
        'FROM devices WHERE devices.id = telemetry.device_id'
    )
    op.execute(
        'INSERT INTO item_placements (id, cabinet_item_id, location_id, started_at) '
        'SELECT gen_random_uuid(), id, location_id, created_at FROM cabinet_items WHERE location_id IS NOT NULL'
    )


def downgrade() -> None:
    op.drop_constraint(op.f('fk_telemetry_location_id_storage_locations'), 'telemetry', type_='foreignkey')
    op.drop_index('ix_telemetry_location_time', table_name='telemetry')
    op.drop_column('telemetry', 'location_id')
    op.drop_column('devices', 'location_since')
    op.drop_index(op.f('ix_item_placements_location_id'), table_name='item_placements')
    op.drop_index(op.f('ix_item_placements_cabinet_item_id'), table_name='item_placements')
    op.drop_table('item_placements')
