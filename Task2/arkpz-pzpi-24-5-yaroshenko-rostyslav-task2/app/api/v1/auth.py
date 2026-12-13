from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep, ClientIP, CurrentUser
from app.schemas.users import LoginRequest, RefreshRequest, RegisterRequest, TokenPair, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, service: AuthServiceDep, ip: ClientIP) -> object:
    return service.register(data, ip)


@router.post("/login", response_model=TokenPair)
def login(data: LoginRequest, service: AuthServiceDep, ip: ClientIP) -> TokenPair:
    return service.login(data, ip)


@router.post("/refresh", response_model=TokenPair)
def refresh(data: RefreshRequest, service: AuthServiceDep) -> TokenPair:
    return service.refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser, service: AuthServiceDep, ip: ClientIP) -> None:
    service.logout(user, ip)
