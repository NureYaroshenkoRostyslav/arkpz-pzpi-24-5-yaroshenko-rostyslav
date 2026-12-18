from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction, FieldLength, Tokens
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import PasswordHasher, TokenService, generate_secret_token, hash_token
from app.models import HealthProfile, RefreshToken, User
from app.repositories.users import RefreshTokenRepository, UserRepository
from app.schemas.users import LoginRequest, RegisterRequest, TokenPair
from app.services.audit import AuditService
from app.services.base import BaseService


class AuthService(BaseService):
    def __init__(
        self,
        session: Session,
        hasher: PasswordHasher,
        tokens: TokenService,
        audit: AuditService,
    ) -> None:
        super().__init__(session)
        self._users = UserRepository(session)
        self._refresh_tokens = RefreshTokenRepository(session)
        self._hasher = hasher
        self._tokens = tokens
        self._audit = audit

    def register(self, data: RegisterRequest, ip_address: str | None) -> User:
        if self._users.get_by_email(data.email):
            raise ConflictError("email_taken")
        user = User(
            email=data.email,
            password_hash=self._hasher.hash(data.password),
            full_name=data.full_name,
            locale=data.locale,
            timezone=data.timezone,
            unit_system=data.unit_system,
        )
        primary_profile = HealthProfile(
            display_name=data.full_name[: FieldLength.SHORT_NAME], is_primary=True
        )
        user.profiles.append(primary_profile)
        self._users.add(user)
        self._audit.record(AuditAction.REGISTER, "user", user.id, user.id, ip_address)
        self._commit()
        return user

    def login(self, data: LoginRequest, ip_address: str | None) -> TokenPair:
        user = self._users.get_by_email(data.email)
        password_valid = (
            self._hasher.verify(user.password_hash, data.password)
            if user is not None
            else self._hasher.verify_absent_user(data.password)
        )
        if user is None or not password_valid:
            raise AuthenticationError("invalid_credentials")
        if not user.is_active:
            raise AuthenticationError("user_inactive")
        if self._hasher.needs_rehash(user.password_hash):
            user.password_hash = self._hasher.hash(data.password)
        user.last_login_at = utc_now()
        tokens = self._issue_tokens(user)
        self._audit.record(AuditAction.LOGIN, "user", user.id, user.id, ip_address)
        self._commit()
        return tokens

    def refresh(self, raw_refresh_token: str) -> TokenPair:
        now = utc_now()
        stored = self._refresh_tokens.get_active(hash_token(raw_refresh_token), now)
        if stored is None:
            raise AuthenticationError("invalid_token")
        user = stored.user
        if not user.is_active:
            raise AuthenticationError("user_inactive")
        stored.revoked_at = now
        tokens = self._issue_tokens(user)
        self._commit()
        return tokens

    def logout(self, user: User, ip_address: str | None) -> None:
        self._refresh_tokens.revoke_all_for_user(user.id, utc_now())
        self._audit.record(AuditAction.LOGOUT, "user", user.id, user.id, ip_address)
        self._commit()

    def _issue_tokens(self, user: User) -> TokenPair:
        raw_refresh = generate_secret_token()
        self._refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(raw_refresh),
                expires_at=utc_now() + self._tokens.refresh_ttl,
            )
        )
        return TokenPair(
            access_token=self._tokens.create_access_token(user.id, user.role),
            refresh_token=raw_refresh,
            token_type=Tokens.BEARER,
            expires_in=self._tokens.access_ttl_seconds,
        )
