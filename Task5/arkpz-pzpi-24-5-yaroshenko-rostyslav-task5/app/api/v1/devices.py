import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, status
from pydantic import AwareDatetime

from app.api.deps import (
    ClientIP,
    ConfigDistributorDep,
    CurrentDevice,
    CurrentUser,
    DeviceServiceDep,
    PageDep,
    TelemetryServiceDep,
)
from app.api.pagination import to_page
from app.core.clock import utc_now
from app.core.enums import AlertStatus
from app.schemas.common import Page
from app.schemas.devices import (
    AlertRead,
    DeviceCreate,
    DeviceCredentials,
    DeviceRead,
    DeviceUpdate,
    TelemetryBatch,
    TelemetryIngestResult,
    TelemetryRead,
)

devices_router = APIRouter(prefix="/devices", tags=["iot devices"])
telemetry_router = APIRouter(prefix="/telemetry", tags=["telemetry"])
alerts_router = APIRouter(prefix="/alerts", tags=["telemetry"])


@devices_router.get("", response_model=Page[DeviceRead])
def list_devices(user: CurrentUser, service: DeviceServiceDep, page: PageDep) -> object:
    return to_page(service.list(user, page.limit, page.offset), page, DeviceRead)


@devices_router.post("", response_model=DeviceCredentials, status_code=status.HTTP_201_CREATED)
def register_device(
    data: DeviceCreate, user: CurrentUser, service: DeviceServiceDep, ip: ClientIP
) -> DeviceCredentials:
    device, token = service.register(user, data, ip)
    return DeviceCredentials(device=DeviceRead.model_validate(device), device_token=token)


@devices_router.get("/{device_id}", response_model=DeviceRead)
def get_device(device_id: uuid.UUID, user: CurrentUser, service: DeviceServiceDep) -> object:
    return service.get(user, device_id)


@devices_router.patch("/{device_id}", response_model=DeviceRead)
def update_device(
    device_id: uuid.UUID,
    data: DeviceUpdate,
    user: CurrentUser,
    service: DeviceServiceDep,
    distributor: ConfigDistributorDep,
    background: BackgroundTasks,
) -> object:
    device = service.update(user, device_id, data)
    background.add_task(distributor.deliver, distributor.message_for(device, utc_now()))
    return device


@devices_router.post("/{device_id}/token", response_model=DeviceCredentials)
def rotate_device_token(
    device_id: uuid.UUID, user: CurrentUser, service: DeviceServiceDep, ip: ClientIP
) -> DeviceCredentials:
    device, token = service.rotate_token(user, device_id, ip)
    return DeviceCredentials(device=DeviceRead.model_validate(device), device_token=token)


@devices_router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(
    device_id: uuid.UUID,
    user: CurrentUser,
    service: DeviceServiceDep,
    distributor: ConfigDistributorDep,
    background: BackgroundTasks,
) -> None:
    serial_number = service.delete(user, device_id)
    background.add_task(distributor.retract, [serial_number])


@devices_router.get("/{device_id}/telemetry", response_model=list[TelemetryRead])
def get_device_telemetry(
    device_id: uuid.UUID,
    user: CurrentUser,
    service: TelemetryServiceDep,
    date_from: AwareDatetime | None = None,
    date_to: AwareDatetime | None = None,
) -> object:
    return service.list_for_device(user, device_id, date_from, date_to)


@telemetry_router.post("", response_model=TelemetryIngestResult)
def ingest_telemetry(
    batch: TelemetryBatch, device: CurrentDevice, service: TelemetryServiceDep
) -> TelemetryIngestResult:
    return service.ingest(device, batch)


@telemetry_router.get("/locations/{location_id}", response_model=list[TelemetryRead])
def get_location_telemetry(
    location_id: uuid.UUID,
    user: CurrentUser,
    service: TelemetryServiceDep,
    date_from: AwareDatetime | None = None,
    date_to: AwareDatetime | None = None,
) -> object:
    return service.list_for_location(user, location_id, date_from, date_to)


@alerts_router.get("", response_model=Page[AlertRead])
def list_alerts(
    user: CurrentUser,
    service: TelemetryServiceDep,
    page: PageDep,
    status_filter: Annotated[AlertStatus | None, Query(alias="status")] = None,
) -> object:
    return to_page(service.list_alerts(user, status_filter, page.limit, page.offset), page, AlertRead)


@alerts_router.get("/{alert_id}", response_model=AlertRead)
def get_alert(alert_id: uuid.UUID, user: CurrentUser, service: TelemetryServiceDep) -> object:
    return service.get_alert(user, alert_id)
