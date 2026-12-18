from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('job_states',
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('status', sa.Enum('running', 'succeeded', 'failed', name='jobstatus', native_enum=False, length=20), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('processed', sa.Integer(), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('name', name=op.f('pk_job_states'))
    )
    op.create_table('certificates',
    sa.Column('kind', sa.Enum('authority', 'server', 'device', name='certificatekind', native_enum=False, length=20), nullable=False),
    sa.Column('common_name', sa.String(length=200), nullable=False),
    sa.Column('device_id', sa.Uuid(), nullable=True),
    sa.Column('serial_number', sa.String(length=40), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('certificate_pem', sa.Text(), nullable=False),
    sa.Column('private_key_pem', sa.Text(), nullable=True),
    sa.Column('not_before', sa.DateTime(timezone=True), nullable=False),
    sa.Column('not_after', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['device_id'], ['devices.id'], name=op.f('fk_certificates_device_id_devices'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_certificates')),
    sa.UniqueConstraint('fingerprint', name=op.f('uq_certificates_fingerprint')),
    sa.UniqueConstraint('serial_number', name=op.f('uq_certificates_serial_number'))
    )
    op.create_index(op.f('ix_certificates_device_id'), 'certificates', ['device_id'], unique=False)
    op.create_index(op.f('ix_certificates_not_after'), 'certificates', ['not_after'], unique=False)
    op.alter_column('alerts', 'max_deviation',
               existing_type=sa.NUMERIC(precision=5, scale=2),
               type_=sa.Numeric(precision=9, scale=2),
               existing_nullable=True)
    op.create_index('uq_alerts_active_parameter', 'alerts', ['location_id', 'parameter'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.add_column('drugs', sa.Column('room_temp_hours_max', sa.Integer(), nullable=True))
    op.add_column('health_profiles', sa.Column('caregiver_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_health_profiles_caregiver_id'), 'health_profiles', ['caregiver_id'], unique=False)
    op.create_foreign_key(op.f('fk_health_profiles_caregiver_id_users'), 'health_profiles', 'users', ['caregiver_id'], ['id'], ondelete='SET NULL')
    op.add_column('instructions', sa.Column('dosage_rules', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column('intakes', sa.Column('snoozed_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('notifications', sa.Column('dedupe_key', sa.String(length=150), nullable=True))
    op.create_unique_constraint(op.f('uq_notifications_user_id'), 'notifications', ['user_id', 'dedupe_key'])
    op.alter_column('recognitions', 'image_path',
               existing_type=sa.VARCHAR(length=500),
               nullable=True)


def downgrade() -> None:
    op.alter_column('recognitions', 'image_path',
               existing_type=sa.VARCHAR(length=500),
               nullable=False)
    op.drop_constraint(op.f('uq_notifications_user_id'), 'notifications', type_='unique')
    op.drop_column('notifications', 'dedupe_key')
    op.drop_column('intakes', 'snoozed_until')
    op.drop_column('instructions', 'dosage_rules')
    op.drop_constraint(op.f('fk_health_profiles_caregiver_id_users'), 'health_profiles', type_='foreignkey')
    op.drop_index(op.f('ix_health_profiles_caregiver_id'), table_name='health_profiles')
    op.drop_column('health_profiles', 'caregiver_id')
    op.drop_column('drugs', 'room_temp_hours_max')
    op.drop_index('uq_alerts_active_parameter', table_name='alerts', postgresql_where=sa.text("status = 'active'"))
    op.alter_column('alerts', 'max_deviation',
               existing_type=sa.Numeric(precision=9, scale=2),
               type_=sa.NUMERIC(precision=5, scale=2),
               existing_nullable=True)
    op.drop_index(op.f('ix_certificates_not_after'), table_name='certificates')
    op.drop_index(op.f('ix_certificates_device_id'), table_name='certificates')
    op.drop_table('certificates')
    op.drop_table('job_states')
