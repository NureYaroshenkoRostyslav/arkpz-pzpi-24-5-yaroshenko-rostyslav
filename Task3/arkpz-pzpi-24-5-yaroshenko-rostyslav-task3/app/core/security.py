import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import Settings
from app.core.constants import Crypto, Tokens
from app.core.enums import UserRole
from app.core.exceptions import AuthenticationError


class PasswordHasher:
    def __init__(self) -> None:
        self._hasher = Argon2Hasher()
        self._dummy_hash = self._hasher.hash(generate_secret_token())

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerifyMismatchError, InvalidHashError):
            return False

    def verify_absent_user(self, password: str) -> bool:
        self.verify(self._dummy_hash, password)
        return False

    def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.check_needs_rehash(password_hash)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def generate_secret_token() -> str:
    return secrets.token_urlsafe(Crypto.SECRET_TOKEN_BYTES)


@dataclass(frozen=True, slots=True)
class AccessTokenPayload:
    user_id: uuid.UUID
    role: UserRole


class TokenService:
    def __init__(self, settings: Settings) -> None:
        self._secret = settings.jwt_secret
        self._algorithm = settings.jwt_algorithm
        self._access_ttl = timedelta(minutes=settings.access_token_ttl_minutes)
        self.refresh_ttl = timedelta(days=settings.refresh_token_ttl_days)

    @property
    def access_ttl_seconds(self) -> int:
        return int(self._access_ttl.total_seconds())

    def create_access_token(self, user_id: uuid.UUID, role: UserRole) -> str:
        issued_at = datetime.now(UTC)
        claims = {
            "sub": str(user_id),
            "role": role.value,
            "type": Tokens.ACCESS_TYPE,
            "iat": issued_at,
            "exp": issued_at + self._access_ttl,
        }
        return jwt.encode(claims, self._secret, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> AccessTokenPayload:
        try:
            claims = jwt.decode(token, self._secret, algorithms=[self._algorithm])
            if claims.get("type") != Tokens.ACCESS_TYPE:
                raise AuthenticationError("invalid_token")
            return AccessTokenPayload(uuid.UUID(claims["sub"]), UserRole(claims["role"]))
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            raise AuthenticationError("invalid_token") from exc
