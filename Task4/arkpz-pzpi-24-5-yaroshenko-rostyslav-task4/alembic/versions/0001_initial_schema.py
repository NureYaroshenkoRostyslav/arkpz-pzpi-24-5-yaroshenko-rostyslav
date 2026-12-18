from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table('active_substances',
    sa.Column('inn_name', sa.String(length=200), nullable=False),
    sa.Column('name_uk', sa.String(length=200), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_active_substances')),
    sa.UniqueConstraint('inn_name', name=op.f('uq_active_substances_inn_name'))
    )
    op.create_table('manufacturers',
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('country', sa.String(length=100), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_manufacturers')),
    sa.UniqueConstraint('name', name=op.f('uq_manufacturers_name'))
    )
    op.create_table('system_settings',
    sa.Column('key', sa.String(length=100), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_system_settings'))
    )
    op.create_table('users',
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('role', sa.Enum('user', 'caregiver', 'organization', 'admin', name='userrole', native_enum=False, length=20), nullable=False),
    sa.Column('locale', sa.Enum('uk', 'en', name='locale', native_enum=False, length=5), nullable=False),
    sa.Column('timezone', sa.String(length=64), nullable=False),
    sa.Column('unit_system', sa.Enum('metric', 'imperial', name='unitsystem', native_enum=False, length=20), nullable=False),
    sa.Column('plan', sa.Enum('free', 'premium', name='subscriptionplan', native_enum=False, length=20), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_table('audit_logs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('action', sa.String(length=100), nullable=False),
    sa.Column('entity', sa.String(length=50), nullable=False),
    sa.Column('entity_id', sa.String(length=64), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_audit_logs_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs'))
    )
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)
    op.create_table('drugs',
    sa.Column('trade_name', sa.String(length=200), nullable=False),
    sa.Column('manufacturer_id', sa.Uuid(), nullable=True),
    sa.Column('dosage_form', sa.String(length=100), nullable=False),
    sa.Column('strength', sa.String(length=100), nullable=True),
    sa.Column('barcode', sa.String(length=13), nullable=True),
    sa.Column('registration_number', sa.String(length=50), nullable=True),
    sa.Column('is_prescription', sa.Boolean(), nullable=False),
    sa.Column('storage_temp_min', sa.Numeric(precision=4, scale=1), nullable=True),
    sa.Column('storage_temp_max', sa.Numeric(precision=4, scale=1), nullable=True),
    sa.Column('storage_humidity_max', sa.SmallInteger(), nullable=True),
    sa.Column('protect_from_light', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('storage_humidity_max IS NULL OR storage_humidity_max BETWEEN 0 AND 100', name=op.f('ck_drugs_storage_humidity_range')),
    sa.CheckConstraint('storage_temp_min IS NULL OR storage_temp_max IS NULL OR storage_temp_min <= storage_temp_max', name=op.f('ck_drugs_storage_temp_range')),
    sa.ForeignKeyConstraint(['manufacturer_id'], ['manufacturers.id'], name=op.f('fk_drugs_manufacturer_id_manufacturers'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_drugs')),
    sa.UniqueConstraint('barcode', name=op.f('uq_drugs_barcode'))
    )
    op.create_index(op.f('ix_drugs_manufacturer_id'), 'drugs', ['manufacturer_id'], unique=False)
    op.create_index('ix_drugs_trade_name_trgm', 'drugs', ['trade_name'], unique=False, postgresql_using='gin', postgresql_ops={'trade_name': 'gin_trgm_ops'})
    op.create_table('health_profiles',
    sa.Column('owner_id', sa.Uuid(), nullable=False),
    sa.Column('display_name', sa.String(length=80), nullable=False),
    sa.Column('is_primary', sa.Boolean(), nullable=False),
    sa.Column('birth_date', sa.Date(), nullable=True),
    sa.Column('sex', sa.Enum('male', 'female', 'other', name='sex', native_enum=False, length=20), nullable=True),
    sa.Column('weight_kg', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('is_pregnant', sa.Boolean(), nullable=False),
    sa.Column('allergies', sa.Text(), nullable=True),
    sa.Column('chronic_conditions', sa.Text(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_health_profiles_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_health_profiles'))
    )
    op.create_index(op.f('ix_health_profiles_owner_id'), 'health_profiles', ['owner_id'], unique=False)
    op.create_table('notifications',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=50), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('is_read', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_notifications_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications'))
    )
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)
    op.create_table('refresh_tokens',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_refresh_tokens_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refresh_tokens')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_refresh_tokens_token_hash'))
    )
    op.create_index(op.f('ix_refresh_tokens_user_id'), 'refresh_tokens', ['user_id'], unique=False)
    op.create_table('storage_locations',
    sa.Column('owner_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('kind', sa.Enum('cabinet', 'fridge', 'bag', 'other', name='locationkind', native_enum=False, length=20), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_storage_locations_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_storage_locations')),
    sa.UniqueConstraint('owner_id', 'name', name=op.f('uq_storage_locations_owner_id'))
    )
    op.create_index(op.f('ix_storage_locations_owner_id'), 'storage_locations', ['owner_id'], unique=False)
    op.create_table('cabinet_items',
    sa.Column('owner_id', sa.Uuid(), nullable=False),
    sa.Column('profile_id', sa.Uuid(), nullable=True),
    sa.Column('drug_id', sa.Uuid(), nullable=False),
    sa.Column('location_id', sa.Uuid(), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=8, scale=2), nullable=False),
    sa.Column('unit', sa.String(length=20), nullable=False),
    sa.Column('expiry_date', sa.Date(), nullable=False),
    sa.Column('opened_at', sa.Date(), nullable=True),
    sa.Column('note', sa.String(length=500), nullable=True),
    sa.Column('status', sa.Enum('active', 'expired', 'finished', name='cabinetitemstatus', native_enum=False, length=20), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('quantity >= 0', name=op.f('ck_cabinet_items_quantity_non_negative')),
    sa.ForeignKeyConstraint(['drug_id'], ['drugs.id'], name=op.f('fk_cabinet_items_drug_id_drugs'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['location_id'], ['storage_locations.id'], name=op.f('fk_cabinet_items_location_id_storage_locations'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_cabinet_items_owner_id_users'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['profile_id'], ['health_profiles.id'], name=op.f('fk_cabinet_items_profile_id_health_profiles'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cabinet_items'))
    )
    op.create_index(op.f('ix_cabinet_items_drug_id'), 'cabinet_items', ['drug_id'], unique=False)
    op.create_index(op.f('ix_cabinet_items_expiry_date'), 'cabinet_items', ['expiry_date'], unique=False)
    op.create_index(op.f('ix_cabinet_items_location_id'), 'cabinet_items', ['location_id'], unique=False)
    op.create_index(op.f('ix_cabinet_items_owner_id'), 'cabinet_items', ['owner_id'], unique=False)
    op.create_table('devices',
    sa.Column('owner_id', sa.Uuid(), nullable=False),
    sa.Column('location_id', sa.Uuid(), nullable=True),
    sa.Column('serial_number', sa.String(length=32), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('firmware_version', sa.String(length=20), nullable=True),
    sa.Column('status', sa.Enum('active', 'inactive', name='devicestatus', native_enum=False, length=20), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('battery_level', sa.SmallInteger(), nullable=True),
    sa.Column('measure_interval_s', sa.Integer(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('battery_level IS NULL OR battery_level BETWEEN 0 AND 100', name=op.f('ck_devices_battery_range')),
    sa.CheckConstraint('measure_interval_s BETWEEN 10 AND 3600', name=op.f('ck_devices_interval_range')),
    sa.ForeignKeyConstraint(['location_id'], ['storage_locations.id'], name=op.f('fk_devices_location_id_storage_locations'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_devices_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_devices')),
    sa.UniqueConstraint('serial_number', name=op.f('uq_devices_serial_number')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_devices_token_hash'))
    )
    op.create_index(op.f('ix_devices_location_id'), 'devices', ['location_id'], unique=False)
    op.create_index(op.f('ix_devices_owner_id'), 'devices', ['owner_id'], unique=False)
    op.create_table('drug_substances',
    sa.Column('drug_id', sa.Uuid(), nullable=False),
    sa.Column('substance_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['drug_id'], ['drugs.id'], name=op.f('fk_drug_substances_drug_id_drugs'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['substance_id'], ['active_substances.id'], name=op.f('fk_drug_substances_substance_id_active_substances'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('drug_id', 'substance_id', name=op.f('pk_drug_substances'))
    )
    op.create_table('instructions',
    sa.Column('drug_id', sa.Uuid(), nullable=False),
    sa.Column('language', sa.Enum('uk', 'en', name='locale', native_enum=False, length=5), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=True),
    sa.Column('indications', sa.Text(), nullable=False),
    sa.Column('dosage', sa.Text(), nullable=False),
    sa.Column('contraindications', sa.Text(), nullable=False),
    sa.Column('side_effects', sa.Text(), nullable=False),
    sa.Column('interactions', sa.Text(), nullable=True),
    sa.Column('storage', sa.Text(), nullable=True),
    sa.Column('contraindication_tags', postgresql.ARRAY(sa.String(length=50)), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['drug_id'], ['drugs.id'], name=op.f('fk_instructions_drug_id_drugs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_instructions')),
    sa.UniqueConstraint('drug_id', 'language', 'version', name=op.f('uq_instructions_drug_id'))
    )
    op.create_index(op.f('ix_instructions_drug_id'), 'instructions', ['drug_id'], unique=False)
    op.create_table('recognitions',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('image_path', sa.String(length=500), nullable=False),
    sa.Column('status', sa.Enum('pending', 'done', 'failed', name='recognitionstatus', native_enum=False, length=20), nullable=False),
    sa.Column('barcode', sa.String(length=13), nullable=True),
    sa.Column('ocr_text', sa.Text(), nullable=True),
    sa.Column('matched_drug_id', sa.Uuid(), nullable=True),
    sa.Column('confidence', sa.Numeric(precision=4, scale=3), nullable=True),
    sa.Column('candidates', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('is_confirmed', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['matched_drug_id'], ['drugs.id'], name=op.f('fk_recognitions_matched_drug_id_drugs'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_recognitions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_recognitions'))
    )
    op.create_index(op.f('ix_recognitions_user_id'), 'recognitions', ['user_id'], unique=False)
    op.create_table('adapted_instructions',
    sa.Column('instruction_id', sa.Uuid(), nullable=False),
    sa.Column('level', sa.Enum('short', 'detailed', name='instructionlevel', native_enum=False, length=20), nullable=False),
    sa.Column('language', sa.Enum('uk', 'en', name='locale', native_enum=False, length=5), nullable=False),
    sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('is_validated', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['instruction_id'], ['instructions.id'], name=op.f('fk_adapted_instructions_instruction_id_instructions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_adapted_instructions')),
    sa.UniqueConstraint('instruction_id', 'level', 'language', name=op.f('uq_adapted_instructions_instruction_id'))
    )
    op.create_index(op.f('ix_adapted_instructions_instruction_id'), 'adapted_instructions', ['instruction_id'], unique=False)
    op.create_table('alerts',
    sa.Column('location_id', sa.Uuid(), nullable=False),
    sa.Column('device_id', sa.Uuid(), nullable=True),
    sa.Column('parameter', sa.Enum('temperature', 'humidity', 'light', name='alertparameter', native_enum=False, length=20), nullable=False),
    sa.Column('severity', sa.Enum('warning', 'critical', name='alertseverity', native_enum=False, length=20), nullable=False),
    sa.Column('status', sa.Enum('active', 'closed', name='alertstatus', native_enum=False, length=20), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('max_deviation', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('message', sa.String(length=300), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['device_id'], ['devices.id'], name=op.f('fk_alerts_device_id_devices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['location_id'], ['storage_locations.id'], name=op.f('fk_alerts_location_id_storage_locations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_alerts'))
    )
    op.create_index(op.f('ix_alerts_location_id'), 'alerts', ['location_id'], unique=False)
    op.create_table('schedules',
    sa.Column('cabinet_item_id', sa.Uuid(), nullable=False),
    sa.Column('profile_id', sa.Uuid(), nullable=True),
    sa.Column('dose_amount', sa.Numeric(precision=6, scale=2), nullable=False),
    sa.Column('dose_unit', sa.String(length=20), nullable=False),
    sa.Column('intake_times', postgresql.ARRAY(sa.Time()), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('dose_amount > 0', name=op.f('ck_schedules_dose_positive')),
    sa.CheckConstraint('end_date IS NULL OR end_date >= start_date', name=op.f('ck_schedules_date_range')),
    sa.ForeignKeyConstraint(['cabinet_item_id'], ['cabinet_items.id'], name=op.f('fk_schedules_cabinet_item_id_cabinet_items'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['profile_id'], ['health_profiles.id'], name=op.f('fk_schedules_profile_id_health_profiles'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_schedules'))
    )
    op.create_index(op.f('ix_schedules_cabinet_item_id'), 'schedules', ['cabinet_item_id'], unique=False)
    op.create_table('telemetry',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('device_id', sa.Uuid(), nullable=False),
    sa.Column('measured_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('temperature_c', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('humidity', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('light_lux', sa.Numeric(precision=8, scale=1), nullable=True),
    sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['device_id'], ['devices.id'], name=op.f('fk_telemetry_device_id_devices'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_telemetry')),
    sa.UniqueConstraint('device_id', 'measured_at', name=op.f('uq_telemetry_device_id'))
    )
    op.create_index('ix_telemetry_device_time', 'telemetry', ['device_id', 'measured_at'], unique=False)
    op.create_table('intakes',
    sa.Column('schedule_id', sa.Uuid(), nullable=False),
    sa.Column('planned_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Enum('planned', 'reminded', 'taken', 'snoozed', 'missed', name='intakestatus', native_enum=False, length=20), nullable=False),
    sa.Column('taken_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('snooze_count', sa.SmallInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['schedule_id'], ['schedules.id'], name=op.f('fk_intakes_schedule_id_schedules'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_intakes')),
    sa.UniqueConstraint('schedule_id', 'planned_at', name=op.f('uq_intakes_schedule_id'))
    )
    op.create_index(op.f('ix_intakes_planned_at'), 'intakes', ['planned_at'], unique=False)
    op.create_index(op.f('ix_intakes_schedule_id'), 'intakes', ['schedule_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_intakes_schedule_id'), table_name='intakes')
    op.drop_index(op.f('ix_intakes_planned_at'), table_name='intakes')
    op.drop_table('intakes')
    op.drop_index('ix_telemetry_device_time', table_name='telemetry')
    op.drop_table('telemetry')
    op.drop_index(op.f('ix_schedules_cabinet_item_id'), table_name='schedules')
    op.drop_table('schedules')
    op.drop_index(op.f('ix_alerts_location_id'), table_name='alerts')
    op.drop_table('alerts')
    op.drop_index(op.f('ix_adapted_instructions_instruction_id'), table_name='adapted_instructions')
    op.drop_table('adapted_instructions')
    op.drop_index(op.f('ix_recognitions_user_id'), table_name='recognitions')
    op.drop_table('recognitions')
    op.drop_index(op.f('ix_instructions_drug_id'), table_name='instructions')
    op.drop_table('instructions')
    op.drop_table('drug_substances')
    op.drop_index(op.f('ix_devices_owner_id'), table_name='devices')
    op.drop_index(op.f('ix_devices_location_id'), table_name='devices')
    op.drop_table('devices')
    op.drop_index(op.f('ix_cabinet_items_owner_id'), table_name='cabinet_items')
    op.drop_index(op.f('ix_cabinet_items_location_id'), table_name='cabinet_items')
    op.drop_index(op.f('ix_cabinet_items_expiry_date'), table_name='cabinet_items')
    op.drop_index(op.f('ix_cabinet_items_drug_id'), table_name='cabinet_items')
    op.drop_table('cabinet_items')
    op.drop_index(op.f('ix_storage_locations_owner_id'), table_name='storage_locations')
    op.drop_table('storage_locations')
    op.drop_index(op.f('ix_refresh_tokens_user_id'), table_name='refresh_tokens')
    op.drop_table('refresh_tokens')
    op.drop_index(op.f('ix_notifications_user_id'), table_name='notifications')
    op.drop_table('notifications')
    op.drop_index(op.f('ix_health_profiles_owner_id'), table_name='health_profiles')
    op.drop_table('health_profiles')
    op.drop_index('ix_drugs_trade_name_trgm', table_name='drugs', postgresql_using='gin', postgresql_ops={'trade_name': 'gin_trgm_ops'})
    op.drop_index(op.f('ix_drugs_manufacturer_id'), table_name='drugs')
    op.drop_table('drugs')
    op.drop_index(op.f('ix_audit_logs_user_id'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.drop_table('system_settings')
    op.drop_table('manufacturers')
    op.drop_table('active_substances')
