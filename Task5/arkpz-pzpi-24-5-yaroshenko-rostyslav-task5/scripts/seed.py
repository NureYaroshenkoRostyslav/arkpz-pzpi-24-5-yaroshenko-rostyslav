import argparse
import json
import math
import sys
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import EmailStr, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.clock import utc_now
from app.core.config import BASE_DIR, get_settings
from app.core.constants import Validation
from app.core.enums import Locale, UserRole
from app.core.security import PasswordHasher, generate_secret_token, hash_token
from app.db.session import get_session_factory
from app.deployment.environment import write_private
from app.models import (
    ActiveSubstance,
    CabinetItem,
    Device,
    Drug,
    HealthProfile,
    Instruction,
    ItemPlacement,
    Manufacturer,
    StorageLocation,
    Telemetry,
    User,
)
from app.schemas.cabinet import ScheduleCreate
from app.services.notifications import NotificationPublisher
from app.services.quotas import QuotaService
from app.services.schedules import ScheduleService

SEED_DATA_PATH = Path(__file__).with_name("seed_data.json")


class SeedSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8-sig", env_prefix="SEED_", extra="ignore"
    )

    admin_email: EmailStr
    admin_password: SecretStr = Field(min_length=Validation.PASSWORD_MIN_LENGTH)
    user_email: EmailStr
    user_password: SecretStr = Field(min_length=Validation.PASSWORD_MIN_LENGTH)


class Seeder:
    def __init__(self, session: Session, credentials: SeedSettings, data: dict[str, Any]) -> None:
        self._session = session
        self._credentials = credentials
        self._data = data
        self._hasher = PasswordHasher()
        self._drugs_by_barcode: dict[str, Drug] = {}

    def run(self) -> str | None:
        if self._session.scalar(select(User).where(User.email == self._credentials.admin_email)):
            return None
        self._seed_catalog()
        self._create_user(
            self._credentials.admin_email,
            self._credentials.admin_password,
            self._data["users"]["admin"]["full_name"],
            UserRole.ADMIN,
        )
        demo = self._data["users"]["demo"]
        user = self._create_user(
            self._credentials.user_email, self._credentials.user_password, demo["full_name"], UserRole.USER
        )
        profiles = self._seed_profiles(user, demo["profiles"])
        locations = self._seed_locations(user, demo["locations"])
        self._session.commit()
        self._seed_cabinet(user, demo["cabinet"], profiles, locations)
        return self._seed_device(user, demo["device"], locations)

    def _seed_catalog(self) -> None:
        manufacturers = {item["name"]: Manufacturer(**item) for item in self._data["manufacturers"]}
        substances = {item["inn_name"]: ActiveSubstance(**item) for item in self._data["substances"]}
        self._session.add_all([*manufacturers.values(), *substances.values()])
        for raw in self._data["drugs"]:
            drug_fields = {
                key: value
                for key, value in raw.items()
                if key not in {"manufacturer", "substances", "instruction"}
            }
            drug = Drug(
                **drug_fields,
                manufacturer=manufacturers[raw["manufacturer"]],
                substances=[substances[name] for name in raw["substances"]],
            )
            text = raw["instruction"]
            drug.instructions.append(
                Instruction(
                    language=Locale.UK,
                    version=1,
                    indications=text["indications"],
                    dosage=text["dosage"],
                    contraindications=text["contraindications"],
                    side_effects=text["side_effects"],
                    interactions=text["interactions"],
                    storage=text["storage"],
                    contraindication_tags=text["tags"],
                    dosage_rules=text.get("dosage_rules", []),
                )
            )
            self._session.add(drug)
            self._drugs_by_barcode[raw["barcode"]] = drug
        self._session.flush()

    def _create_user(self, email: str, password: SecretStr, full_name: str, role: UserRole) -> User:
        user = User(
            email=email.lower(),
            password_hash=self._hasher.hash(password.get_secret_value()),
            full_name=full_name,
            role=role,
        )
        self._session.add(user)
        self._session.flush()
        return user

    def _seed_profiles(self, user: User, raw_profiles: list[dict[str, Any]]) -> dict[str, HealthProfile]:
        profiles = {}
        for raw in raw_profiles:
            profile = HealthProfile(
                owner_id=user.id,
                **{**raw, "birth_date": date.fromisoformat(raw["birth_date"])},
            )
            self._session.add(profile)
            profiles[profile.display_name] = profile
        self._session.flush()
        return profiles

    def _seed_locations(self, user: User, raw_locations: list[dict[str, Any]]) -> dict[str, StorageLocation]:
        locations = {}
        for raw in raw_locations:
            location = StorageLocation(owner_id=user.id, **raw)
            self._session.add(location)
            locations[location.name] = location
        self._session.flush()
        return locations

    def _seed_cabinet(
        self,
        user: User,
        raw_items: list[dict[str, Any]],
        profiles: dict[str, HealthProfile],
        locations: dict[str, StorageLocation],
    ) -> None:
        today = date.today()
        schedules = ScheduleService(
            self._session,
            get_settings(),
            QuotaService(self._session),
            NotificationPublisher(self._session),
        )
        for raw in raw_items:
            profile = profiles.get(raw.get("profile", ""))
            item = CabinetItem(
                owner_id=user.id,
                profile_id=profile.id if profile else None,
                drug_id=self._drugs_by_barcode[raw["barcode"]].id,
                location_id=locations[raw["location"]].id,
                quantity=Decimal(raw["quantity"]),
                unit=raw["unit"],
                expiry_date=today + timedelta(days=raw["expiry_days"]),
                created_at=utc_now() - timedelta(days=raw.get("stored_days", 0)),
            )
            item.placements = [ItemPlacement(location_id=item.location_id, started_at=item.created_at)]
            self._session.add(item)
            self._session.commit()
            plan = raw.get("schedule")
            if plan is None:
                continue
            schedules.create(
                user,
                ScheduleCreate(
                    cabinet_item_id=item.id,
                    profile_id=item.profile_id,
                    dose_amount=Decimal(plan["dose_amount"]),
                    dose_unit=plan["dose_unit"],
                    intake_times=[time.fromisoformat(value) for value in plan["intake_times"]],
                    start_date=today,
                    end_date=today + timedelta(days=plan["days"]),
                ),
            )

    def _seed_device(self, user: User, raw: dict[str, Any], locations: dict[str, StorageLocation]) -> str:
        raw_token = generate_secret_token()
        device = Device(
            owner_id=user.id,
            location_id=locations[raw["location"]].id,
            serial_number=raw["serial_number"],
            name=raw["name"],
            token_hash=hash_token(raw_token),
            firmware_version=raw["firmware_version"],
            battery_level=raw["battery_level"],
            last_seen_at=utc_now(),
        )
        self._session.add(device)
        self._session.flush()
        self._session.add_all(self._telemetry_series(device))
        self._session.commit()
        return raw_token

    def _telemetry_series(self, device: Device) -> list[Telemetry]:
        config = self._data["telemetry"]
        step = timedelta(minutes=config["step_minutes"])
        points = int(timedelta(hours=config["hours"]) / step)
        start = utc_now().replace(second=0, microsecond=0) - step * points
        return [
            Telemetry(
                device_id=device.id,
                location_id=device.location_id,
                measured_at=start + step * index,
                temperature_c=Decimal(
                    str(
                        round(
                            config["base_temperature_c"]
                            + config["amplitude_c"] * math.sin(2 * math.pi * index / points),
                            2,
                        )
                    )
                ),
                humidity=Decimal(config["humidity"]),
                light_lux=Decimal(config["light_lux"]),
            )
            for index in range(points)
        ]


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fill the database with demo data")
    parser.add_argument(
        "--device-env",
        type=Path,
        help="write the demo device serial and token to this file instead of printing the token",
    )
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    data = json.loads(SEED_DATA_PATH.read_text(encoding="utf-8"))
    with get_session_factory()() as session:
        device_token = Seeder(session, SeedSettings(), data).run()
    if device_token is None:
        print("Seed data already present, nothing to do.")
        return
    print("Seed data created.")
    serial_number = data["users"]["demo"]["device"]["serial_number"]
    if arguments.device_env is None:
        print(f"Demo device {serial_number} token (shown once): {device_token}")
        return
    write_private(arguments.device_env, f"DEVICE_SERIAL={serial_number}\nDEVICE_TOKEN={device_token}\n")
    print(f"Demo device {serial_number} credentials written to {arguments.device_env}")


if __name__ == "__main__":
    main()
