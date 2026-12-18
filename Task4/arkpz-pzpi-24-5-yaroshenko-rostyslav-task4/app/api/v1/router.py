from fastapi import APIRouter

from app.api.v1 import admin, auth, cabinet, devices, drugs, users

api_router = APIRouter()

for router in (
    auth.router,
    users.me_router,
    users.admin_router,
    admin.router,
    drugs.router,
    drugs.reference_router,
    cabinet.locations_router,
    cabinet.cabinet_router,
    cabinet.schedules_router,
    cabinet.intakes_router,
    cabinet.recognitions_router,
    devices.devices_router,
    devices.telemetry_router,
    devices.alerts_router,
):
    api_router.include_router(router)
